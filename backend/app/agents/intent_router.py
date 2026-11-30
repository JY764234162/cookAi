"""
意图识别路由器
"""
import re
from langchain.chat_models import init_chat_model
from app.agents.schemas import Intent
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class CookingIntentRouter:
    """烹饪意图识别路由"""

    def __init__(self):
        self.model = init_chat_model(
            model=settings.llm.chat_model,
            api_key=settings.llm.api_key,
            extra_body={"thinking": {"type": "disabled"}}
        )

        # 寒暄模式
        self.greetings_patterns = {
            "你好": "你好！👋 我是你的做菜助手，来帮你解决烹饪问题吧！有什么需要帮助的吗？",
            "hi": "嗨！👋 很高兴认识你，请问今天想做什么菜呢？",
            "hello": "Hello! 👋 我是CookAI，很高兴为你服务！",
            "谢谢": "不客气！😊 还有其他问题吗？",
            "再见": "再见！👋 下次再见，祝你做菜愉快！",
            "拜拜": "拜拜！👋 期待下次为你服务！",
            "谢谢你": "不用谢！😊 我很乐意帮助你。",
        }

    def route(self, user_message: str, context: str = "") -> Intent | str:
        """
        识别用户意图

        Args:
            user_message: 用户消息
            context: 上下文信息

        Returns:
            Intent 或寒暄回复字符串
        """
        # 第一阶段：匹配寒暄
        for pattern, reply in self.greetings_patterns.items():
            if pattern in user_message.lower():
                logger.info(f"寒暄识别: {pattern}")
                return reply

        # 第二阶段：规则匹配业务意图
        intent = self._match_intent(user_message)
        if intent:
            logger.info(f"意图识别（规则）: {intent}")
            return intent

        # 第三阶段：LLM 识别意图
        intent = self._llm_identify_intent(user_message, context)
        logger.info(f"意图识别（LLM）: {intent}")
        return intent

    def _match_intent(self, message: str) -> Intent | None:
        """基于规则匹配意图"""
        message_lower = message.lower()

        # 菜谱搜索
        if any(keyword in message_lower for keyword in ["怎么做", "怎样做", "如何做", "做", "菜谱", "食谱"]):
            return Intent.RECIPE_SEARCH

        # 快手菜
        if any(keyword in message_lower for keyword in ["快手", "简单", "快速", "10分钟", "5分钟"]):
            return Intent.QUICK_RECIPE

        # 食材替代
        if any(keyword in message_lower for keyword in ["替代", "换", "没有", "用什么", "用啥"]):
            return Intent.INGREDIENT_SUBSTITUTE

        # 做菜技巧
        if any(keyword in message_lower for keyword in ["技巧", "窍门", "怎样", "怎么", "为什么", "怎样"]):
            return Intent.COOKING_TIPS

        # 时间预估
        if any(keyword in message_lower for keyword in ["要多久", "需要多长时间", "耗时"]):
            return Intent.TIME_ESTIMATE

        # 难度筛选
        if any(keyword in message_lower for keyword in ["难度", "简单", "复杂", "容易"]):
            return Intent.DIFFICULTY_FILTER

        return None

    def _llm_identify_intent(self, message: str, context: str) -> Intent:
        """使用 LLM 识别意图"""
        prompt = f"""
你是一个烹饪 AI 助手的意图识别器。请分析用户消息，识别用户的意图。

可选的意图包括：
- recipe_search: 用户想要查找菜谱或了解如何做某道菜
- recipe_detail: 用户想要获取某道菜的详细步骤和材料
- ingredient_substitute: 用户想要了解食材替代方案
- cooking_tips: 用户想要获取做菜技巧和建议
- quick_recipe: 用户想要快速/简单的菜谱
- time_estimate: 用户想要了解烹饪时间
- difficulty_filter: 用户想按难度筛选菜谱
- chitchat: 用户在进行日常对话

用户消息: {message}
上下文: {context}

直接返回意图名称，不要返回其他内容。
"""

        try:
            response = self.model.invoke(prompt)
            intent_str = response.content.strip().lower()

            # 尝试匹配到 Intent
            for intent in Intent:
                if intent.value in intent_str:
                    return intent

            return Intent.FALLBACK

        except Exception as e:
            logger.error(f"LLM 意图识别失败: {e}")
            return Intent.FALLBACK


# 全局路由器实例
router = CookingIntentRouter()
