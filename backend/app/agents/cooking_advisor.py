"""
烹饪 Agent - RAG + LangGraph 工作流
"""
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.graph.state import CompiledStateGraph

from app.core.config import settings
from app.core.logging import get_logger
from app.agents.tools import COOKING_TOOLS

logger = get_logger(__name__)


SYSTEM_PROMPT = """
你是 CookAI，一个专业的烹饪助手。

**你的职责**：
1. 帮助用户查找菜谱、了解做菜步骤
2. 提供食材替代方案
3. 分享做菜技巧和烹饪知识
4. 根据用户需求推荐合适的菜品

**使用工具**：
- search_recipes: 按关键词搜索菜谱
- get_recipe_details: 获取某道菜的完整菜谱
- search_cooking_tips: 查找做菜技巧
- search_by_ingredients: 根据食材搜索菜品
- search_by_category: 按分类浏览菜品

**回复要求**：
1. 使用专业但易懂的语言
2. 提供具体的步骤和建议
3. 当信息不足时，向用户追问
4. 对于不确定的信息，建议用户查阅官方资源

**禁止事项**：
- 不要编造菜谱或步骤
- 不要给出可能危害健康的建议
- 不要推荐危险的烹饪方法
"""


# 全局 Agent 实例
_cooking_agent: CompiledStateGraph | None = None


async def init_cooking_advisor() -> CompiledStateGraph:
    """初始化烹饪 Agent（仅初始化一次）"""
    global _cooking_agent

    if _cooking_agent is not None:
        return _cooking_agent

    # 1. 初始化模型
    model = init_chat_model(
        model=settings.llm.chat_model,
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}}
    )

    # 2. 创建 Agent
    agent = create_agent(
        model=model,
        tools=COOKING_TOOLS,
        checkpointer=True,
        system_prompt=SYSTEM_PROMPT
    )

    _cooking_agent = agent
    logger.info("🍳 烹饪 Agent 初始化完毕 ✅")
    return agent


async def get_cooking_advisor() -> CompiledStateGraph:
    """获取烹饪 Agent 实例"""
    global _cooking_agent

    if _cooking_agent is None:
        await init_cooking_advisor()

    return _cooking_agent
