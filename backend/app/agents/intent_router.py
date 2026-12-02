"""
意图识别路由器：一次 LLM 调用完成 意图分类 + 槽位提取 + 指代消解 + 澄清判断
"""
from langchain.chat_models import init_chat_model
from langchain_core.messages import BaseMessage

from app.agents.schemas import Intent, IntentResult
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """你是 CookAI（厨房 AI 助手）的意图识别器。根据对话历史和用户最新消息，输出结构化路由结果。

## 可选意图
- recipe_search：查找菜谱、了解某道菜怎么做（如"红烧肉怎么做"）
- step_qa：针对某道菜的步骤/细节追问（如"炒糖色用什么火"）
- nutrition_qa：询问某道菜的热量/营养（如"红烧肉多少卡"）
- ingredient_search：用户给出食材、问能做什么菜（如"我有鸡蛋和西红柿"）
- recipe_recommend：求推荐（如"推荐几个素菜"、"有什么下饭菜"）
- cook_start：用户想开始做某道菜、要分步带着做（如"我要做红烧肉"、"教我一步步做可乐鸡翅"）
- cook_control：做菜模式中的流程指令（"下一步"、"上一步"、"再说一遍"、"退出做菜"、"不做了"）
- remember：用户**主动要求记住**某条偏好（如"帮我记住我不吃香菜"、"记住我家有烤箱"）
- chitchat：闲聊寒暄、感谢、告别，与做菜无关的日常对话
- fallback：与做菜完全无关且无法回答的问题（如"今天天气怎么样"）

## 规则
1. resolved_query：结合历史把用户的话补全成独立完整的查询。例如历史在聊"红烧肉"，用户问"那要多少油"，resolved_query 应为"红烧肉要放多少油"。无历史时等于用户原话。
2. 指代消解后如果本轮意图与上一轮相同（继续追问同一道菜），按实际语义选 recipe_search/step_qa/nutrition_qa，不要选别的。
3. need_clarify 仅在信息严重不足时置 true（如"我想做个菜"、"随便推荐点啥"没有任何方向），并给出简短反问 clarify_question。用户给出了食材/菜名/分类等任何方向都不要反问。
4. 槽位提取：dish_name（菜品名）、ingredients（食材列表）、category（分类：素菜/肉菜/水产/汤/主食/早餐/甜品/饮品/半成品/调料）。
5. 用户处于做菜模式时（见下方"当前状态"）：流程指令（下一步/继续/上一步/退出）选 cook_control；做菜过程中的提问（如"这步用什么火"、"没有料酒怎么办"）仍选 step_qa；明确说开始做另一道菜选 cook_start。**没有"当前状态"时用户不在做菜模式，绝不能选 cook_control**，"下一步"这类话按实际语义判断（通常是 clarify 或 chitchat）。
"""


class CookingIntentRouter:
    """LLM 意图路由器（结构化输出）"""

    def __init__(self):
        model = init_chat_model(
            settings.llm.chat_model,
            api_key=settings.llm.api_key,
            extra_body={"thinking": {"type": "disabled"}},
        )
        self.route_model = model.with_structured_output(IntentResult).with_config({
            "tags": ["nostream"]
        })

    async def route(self, messages: list[BaseMessage], cooking: dict | None = None) -> IntentResult:
        """
        识别用户意图

        Args:
            messages: 完整对话历史（最后一条为当前用户消息）
            cooking: 做菜模式状态（{"recipe", "steps", "index"}），用于区分流程指令与提问

        Returns:
            IntentResult（意图 + 槽位 + 消解后查询 + 澄清判断）
        """
        # 历史 + 当前消息一起传给模型，由模型完成指代消解
        # 过滤删除标记消息，避免污染上下文
        history = [
            m for m in messages if getattr(m, "name", None) != "__deletion__"
        ][-6:]  # 只带最近 3 轮，避免上下文过长

        system = SYSTEM_PROMPT
        if cooking and cooking.get("steps"):
            system += (
                f"\n\n【当前状态】用户正在做菜模式中：《{cooking.get('recipe')}》，"
                f"第 {cooking.get('index', 0) + 1}/{len(cooking['steps'])} 步。"
            )
        invoke_messages = [("system", system), *history]

        try:
            result: IntentResult = await self.route_model.ainvoke(invoke_messages)
            logger.info(
                f"意图: {result.intent.value} | 消解后: {result.resolved_query} "
                f"| 槽位: dish={result.dish_name} ingredients={result.ingredients} "
                f"category={result.category} | clarify={result.need_clarify}"
            )
            return result
        except Exception as e:
            logger.error(f"❌ 意图识别失败: {e}")
            return IntentResult(
                intent=Intent.FALLBACK,
                resolved_query=messages[-1].content if messages else "",
            )


# 全局路由器实例
router = CookingIntentRouter()
