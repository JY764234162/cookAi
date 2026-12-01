"""
烹饪聊天服务
"""
from langchain_core.messages import HumanMessage

from app.agents import build_orchestrator
from app.core.logging import get_logger

logger = get_logger(__name__)


class CookingChatService:
    """烹饪聊天服务（内存会话，Phase 3 再换 postgres checkpointer）"""

    def __init__(self):
        self.orchestrator = build_orchestrator()
        self.sessions: dict[str, dict] = {}  # thread_id -> 会话状态
        logger.info("🎯 聊天服务初始化完毕")

    def _get_state(self, thread_id: str) -> dict:
        return self.sessions.get(thread_id) or {"messages": [], "clarify_count": 0}

    async def chat(self, user_message: str, thread_id: str = "default") -> str:
        """处理用户消息，返回 AI 回复"""
        try:
            state = self._get_state(thread_id)
            state["messages"].append(HumanMessage(content=user_message))

            state = await self.orchestrator.ainvoke(state)
            self.sessions[thread_id] = state

            return state["messages"][-1].content

        except Exception as e:
            logger.error(f"聊天处理失败: {e}")
            return f"抱歉，我处理时出了问题: {str(e)}"

    async def chat_stream(self, user_message: str, thread_id: str = "default"):
        """流式处理（当前为非流式实现的占位：一次性返回完整回复）"""
        reply = await self.chat(user_message, thread_id)
        yield reply


# 全局聊天服务实例
_chat_service: CookingChatService | None = None


async def get_chat_service() -> CookingChatService:
    """获取全局聊天服务实例"""
    global _chat_service

    if _chat_service is None:
        _chat_service = CookingChatService()

    return _chat_service
