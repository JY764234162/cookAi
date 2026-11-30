"""
烹饪聊天服务
"""
from langchain_core.messages import HumanMessage, AIMessage
from app.agents import CookingAgentState, init_cooking_orchestrator
from app.core.logging import get_logger

logger = get_logger(__name__)


class CookingChatService:
    """烹饪聊天服务"""

    def __init__(self):
        self.orchestrator = None
        self.thread_id = "default"

    async def initialize(self):
        """初始化服务"""
        self.orchestrator = await init_cooking_orchestrator()
        logger.info("🎯 聊天服务初始化完毕")

    async def chat(self, user_message: str) -> str:
        """
        处理用户消息

        Args:
            user_message: 用户输入的消息

        Returns:
            AI 的回复
        """
        if not self.orchestrator:
            await self.initialize()

        try:
            # 创建初始状态
            state = CookingAgentState(
                messages=[HumanMessage(content=user_message)]
            )

            # 执行工作流
            config = {"configurable": {"thread_id": self.thread_id}}
            result = await self.orchestrator.ainvoke(state, config)

            # 提取最后一条 AI 消息
            if result.messages:
                last_message = result.messages[-1]
                if isinstance(last_message, AIMessage):
                    return last_message.content

            return "抱歉，我没有生成有效的回复。"

        except Exception as e:
            logger.error(f"聊天处理失败: {e}")
            return f"抱歉，我处理时出了问题: {str(e)}"

    async def chat_stream(self, user_message: str):
        """
        流式处理用户消息（用于 SSE）

        Args:
            user_message: 用户输入的消息

        Yields:
            流式响应文本
        """
        if not self.orchestrator:
            await self.initialize()

        try:
            # 创建初始状态
            state = CookingAgentState(
                messages=[HumanMessage(content=user_message)]
            )

            # 执行工作流（流式）
            config = {"configurable": {"thread_id": self.thread_id}}

            async for event in self.orchestrator.astream(state, config):
                # 处理流事件
                if "messages" in event:
                    messages = event["messages"]
                    if messages:
                        last_msg = messages[-1]
                        if isinstance(last_msg, AIMessage):
                            yield last_msg.content

        except Exception as e:
            logger.error(f"流式聊天失败: {e}")
            yield f"抱歉，我处理时出了问题: {str(e)}"


# 全局聊天服务实例
_chat_service: CookingChatService | None = None


async def get_chat_service() -> CookingChatService:
    """获取全局聊天服务实例"""
    global _chat_service

    if _chat_service is None:
        _chat_service = CookingChatService()
        await _chat_service.initialize()

    return _chat_service
