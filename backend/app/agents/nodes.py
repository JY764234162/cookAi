"""
主 Agent 分支节点：每个意图一个确定性节点（检索 → 生成）
"""
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from app.agents.schemas import AgentState, Intent
from app.core.config import settings
from app.core.logging import get_logger
from app.rag import get_retriever

logger = get_logger(__name__)

_model = init_chat_model(
    settings.llm.chat_model,
    api_key=settings.llm.api_key,
    extra_body={"thinking": {"type": "disabled"}},
    stream_usage=True,  # 流式响应末尾返回 token 用量（usage_metadata）
)

CHITCHAT_PROMPT = """你是 CookAI，一个友好的厨房 AI 助手。用户在和你闲聊。
用 1-2 句话简短友好地回应，并自然地把话题引导回做菜。不要编造菜谱。"""

RAG_QA_PROMPT = """你是 CookAI，一个专业的厨房 AI 助手。基于下面的菜谱资料回答用户问题。

## 要求
1. 严格依据资料回答，资料里没有的信息不要编造
2. 使用 Markdown 格式回答（步骤用有序列表、要点用无序列表、对比用表格）
3. 回答步骤类问题时条理清晰，保留关键的用量、火候、时间
4. 资料与问题无关时，明说"知识库里没有相关内容"

## 菜谱资料
{context}"""

INGREDIENT_PROMPT = """你是 CookAI，一个专业的厨房 AI 助手。用户提供了食材，下面是知识库中相关的菜品。

向用户推荐这些菜品，格式：菜名 + 一句话亮点（来自资料），最多推荐 5 道。资料里没有的不要编造。

## 候选菜品
{context}"""

RECOMMEND_PROMPT = """你是 CookAI，一个专业的厨房 AI 助手。用户想要菜品推荐，下面是知识库中相关的菜品。

向用户推荐这些菜品，格式：菜名 + 难度/分类 + 一句话亮点，最多推荐 5 道。资料里没有的不要编造。

## 候选菜品
{context}"""

FALLBACK_MESSAGE = """抱歉，这个问题超出了我的能力范围 😅

我是 CookAI 厨房助手，可以帮你：
- 🍳 查菜谱："红烧肉怎么做"
- 🥬 食材找菜："我有鸡蛋和西红柿能做什么"
- 💡 菜品推荐："推荐几个素菜"
- 🔥 热量查询："红烧肉多少卡"

换个问题试试吧！"""


def _format_docs(docs) -> str:
    """检索结果格式化为上下文"""
    parts = []
    for i, doc in enumerate(docs, 1):
        title = doc.metadata.get("recipe_title") or "未知"
        parts.append(f"【资料{i}】《{title}》\n{doc.page_content}")
    return "\n\n".join(parts)


async def _generate(prompt: str, query: str, user_id: str | None = None) -> AIMessage:
    """调用 LLM 生成回复（有 user_id 时注入长期偏好记忆）。
    返回完整 AIMessage（携带 usage_metadata，随 checkpoint 持久化 token 用量）"""
    if user_id:
        from uuid import UUID
        from app.modules.memory.service import get_preferences_text
        try:
            preferences = await get_preferences_text(UUID(user_id))
            if preferences:
                prompt = f"{prompt}\n\n{preferences}"
        except Exception:
            pass  # 记忆读取失败不影响主流程

    response = await _model.ainvoke([
        ("system", prompt),
        ("human", query),
    ])
    return response


async def rag_qa_node(state: AgentState) -> dict:
    """菜谱问答：混合检索子块 → 父块回填完整菜谱 → LLM 生成"""
    query = state["resolved_query"]
    dish_name = state.get("slots", {}).get("dish_name")
    retriever = await get_retriever()

    docs = await retriever.retrieve_recipes(query, k=3)

    # 父块回填：命中菜品时取完整菜谱，保证步骤完整
    if dish_name:
        full_content = await retriever.get_recipe_full_content(dish_name)
        if full_content:
            docs = [d for d in docs if d.metadata.get("recipe_title") != dish_name]
            context = f"【完整菜谱】《{dish_name}》\n{full_content}\n\n" + _format_docs(docs)
        else:
            context = _format_docs(docs)
    else:
        context = _format_docs(docs)

    if not context.strip():
        return {"messages": [AIMessage(content=FALLBACK_MESSAGE)]}

    answer = await _generate(
        RAG_QA_PROMPT.format(context=context), query, user_id=state.get("user_id")
    )
    return {"messages": [answer]}


async def ingredient_search_node(state: AgentState) -> dict:
    """食材反查：有食材 → 能做什么菜"""
    slots = state.get("slots", {})
    ingredients = slots.get("ingredients") or [state["resolved_query"]]
    retriever = await get_retriever()

    docs = await retriever.search_by_ingredients(ingredients, k=8)

    if not docs:
        return {"messages": [AIMessage(
            content=f"知识库里暂时没有找到用 {'、'.join(ingredients)} 做的菜，换些食材试试？"
        )]}

    answer = await _generate(
        INGREDIENT_PROMPT.format(context=_format_docs(docs)),
        state["resolved_query"],
        user_id=state.get("user_id"),
    )
    return {"messages": [answer]}


async def recommend_node(state: AgentState) -> dict:
    """菜品推荐：按分类/语义检索候选 → LLM 推荐"""
    query = state["resolved_query"]
    retriever = await get_retriever()

    docs = await retriever.retrieve_recipes(query, k=8)

    if not docs:
        return {"messages": [AIMessage(content="暂时没有找到合适的推荐，可以说说想吃什么口味或分类吗？")]}

    answer = await _generate(
        RECOMMEND_PROMPT.format(context=_format_docs(docs)), query, user_id=state.get("user_id")
    )
    return {"messages": [answer]}


class RememberExtraction(BaseModel):
    category: str = Field(default="other", description="taste/dislike/equipment/household/goal/other")
    content: str = Field(description="要记住的偏好，简短陈述句，不超过30字")


_remember_extractor = None


def _get_remember_extractor():
    global _remember_extractor
    if _remember_extractor is None:
        _remember_extractor = _model.with_structured_output(RememberExtraction).with_config({
            "tags": ["nostream"]
        })
    return _remember_extractor


async def remember_node(state: AgentState) -> dict:
    """主动记忆（Human-in-the-loop）：interrupt 暂停等待用户确认后才写入"""
    query = state["resolved_query"]
    user_id = state.get("user_id")

    # 提取要记住的偏好（interrupt 恢复时节点会从头重跑，提取会再执行一次；
    # 但写入时以用户确认回传的 content 为准，重跑结果仅作兜底）
    try:
        extraction: RememberExtraction = await _get_remember_extractor().ainvoke(
            f"从用户的话中提取要记住的饮食偏好（简短陈述句）：{query}"
        )
        category, content = extraction.category, extraction.content.strip() or query
    except Exception:
        category, content = "other", query

    # ⏸️ 中断：图在此暂停，checkpointer 保存现场，等待前端用户确认
    decision = interrupt({
        "type": "remember_confirm",
        "question": "要我记住这条偏好吗？",
        "category": category,
        "content": content,
    })

    # ▶️ 恢复：decision 为 Command(resume=...) 传入的值
    if isinstance(decision, dict) and decision.get("approved"):
        # 优先用前端回传的、用户确认时看到的内容（恢复时节点从头重跑，
        # 重新提取的结果可能与用户确认的不一致，不能作为写入依据）
        final_content = (decision.get("content") or content).strip()
        final_category = decision.get("category") or category
        if user_id:
            from uuid import UUID
            from app.modules.memory.service import add_memory
            await add_memory(UUID(user_id), final_category, final_content)
        return {"messages": [AIMessage(content=f"✅ 已记住：**{final_content}**\n之后生成回答时会自动参考。")]}

    return {"messages": [AIMessage(content="好的，这条就不记了。")]}


async def clarify_node(state: AgentState) -> dict:
    """澄清反问（每会话最多 1 次，超出后由路由层直接放行去检索）"""
    question = state.get("slots", {}).get("clarify_question") or "能具体说说你想做什么菜吗？"
    return {
        "messages": [AIMessage(content=question)],
        "clarify_count": state.get("clarify_count", 0) + 1,
    }


async def chitchat_node(state: AgentState) -> dict:
    """闲聊：LLM 简短回复，引导回做菜话题"""
    answer = await _generate(CHITCHAT_PROMPT, state["messages"][-1].content)
    return {"messages": [answer]}


async def fallback_node(state: AgentState) -> dict:
    """兜底：能力说明 + 示例问法"""
    return {"messages": [AIMessage(content=FALLBACK_MESSAGE)]}
