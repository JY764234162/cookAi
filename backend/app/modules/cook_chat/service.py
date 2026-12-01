"""
烹饪聊天服务（会话状态由 PostgreSQL checkpointer 持久化，按用户隔离）
"""
import asyncio
from datetime import datetime, timezone
from uuid import UUID

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command
from sqlalchemy import select, delete

from app.agents import build_orchestrator
from app.core.config import settings
from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.modules.cook_chat.models import ChatSession
from app.modules.memory.service import extract_and_save

logger = get_logger(__name__)


def _thread_id(user_id: UUID, session_id: str) -> str:
    """checkpointer 线程 ID：用户前缀天然隔离"""
    return f"{user_id}:{session_id}"


class CookingChatService:
    """烹饪聊天服务"""

    def __init__(self):
        self.orchestrator = None
        self._checkpointer = None
        self._checkpointer_cm = None

    async def initialize(self):
        """初始化 checkpointer（PG 存会话状态）和主 Agent"""
        # from_conn_string 是 async context manager，持有连接池，需手动管理生命周期
        self._checkpointer_cm = AsyncPostgresSaver.from_conn_string(
            settings.database.checkpoint_url
        )
        self._checkpointer = await self._checkpointer_cm.__aenter__()
        await self._checkpointer.setup()  # 首次自动建 checkpoint 相关表

        self.orchestrator = build_orchestrator(checkpointer=self._checkpointer)
        logger.info("🎯 聊天服务初始化完毕（checkpointer: PostgreSQL）")

    async def close(self):
        """关闭 checkpointer 连接池"""
        if self._checkpointer_cm is not None:
            await self._checkpointer_cm.__aexit__(None, None, None)
            self._checkpointer_cm = None

    # ============ 聊天 ============

    async def chat(self, user_message: str, user_id: UUID, session_id: str) -> str:
        """处理用户消息，返回 AI 回复（历史由 checkpointer 恢复）"""
        try:
            await self._touch_session(user_id, session_id, user_message)
            config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}

            # 只传本轮新消息，历史消息和 clarify_count 由 checkpointer 恢复合并
            state = await self.orchestrator.ainvoke(
                {
                    "messages": [HumanMessage(content=user_message)],
                    "user_id": str(user_id),
                },
                config=config,
            )

            # 图进入中断（等待人工确认）时，非流式接口无法交互，提示用户
            if await self._pending_interrupt(config):
                return "⏸️ 该操作需要确认，请使用支持确认的界面（流式对话）完成。"

            reply = state["messages"][-1].content

            # 后台异步提取长期记忆，不阻塞响应
            asyncio.create_task(extract_and_save(user_id, user_message, reply))

            return reply

        except Exception as e:
            logger.error(f"聊天处理失败: {e}")
            return f"抱歉，我处理时出了问题: {str(e)}"

    async def chat_stream(self, user_message: str, user_id: UUID, session_id: str):
        """流式处理：逐 token yield LLM 输出（意图分类等内部调用带 nostream 标签，不转发）"""
        try:
            await self._touch_session(user_id, session_id, user_message)
            config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}

            full_reply = ""
            yielded = False
            async for event in self.orchestrator.astream_events(
                {
                    "messages": [HumanMessage(content=user_message)],
                    "user_id": str(user_id),
                },
                config=config,
                version="v2",
            ):
                if event["event"] != "on_chat_model_stream":
                    continue
                if "nostream" in event.get("tags", []):
                    continue  # 意图分类等结构化输出不流给前端

                chunk = event["data"]["chunk"]
                if chunk.content:
                    yielded = True
                    full_reply += chunk.content
                    yield chunk.content

            # fallback 等不经过 LLM 的节点没有流事件，结束后补发最终消息
            if not yielded:
                snapshot = await self.orchestrator.aget_state(config)
                messages = snapshot.values.get("messages", []) if snapshot.values else []
                if messages and isinstance(messages[-1], AIMessage):
                    full_reply = messages[-1].content
                    yield full_reply

            # 后台异步提取长期记忆，不阻塞响应
            if full_reply:
                asyncio.create_task(extract_and_save(user_id, user_message, full_reply))

        except Exception as e:
            logger.error(f"流式聊天失败: {e}")
            yield f"抱歉，我处理时出了问题: {str(e)}"

    async def _pending_interrupt(self, config: dict) -> dict | None:
        """检查图是否处于中断状态，返回 interrupt 携带的 payload"""
        snapshot = await self.orchestrator.aget_state(config)
        interrupts = getattr(snapshot, "interrupts", None) or ()
        return interrupts[0].value if interrupts else None

    async def get_pending_interrupt(self, user_id: UUID, session_id: str) -> dict | None:
        """对外：查询会话是否有待确认的中断（前端流结束后轮询）"""
        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}
        return await self._pending_interrupt(config)

    async def resume(self, user_id: UUID, session_id: str, approved: bool) -> str:
        """恢复中断的图：Command(resume=...) 传回用户决定，返回最终 AI 回复"""
        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}
        state = await self.orchestrator.ainvoke(
            Command(resume={"approved": approved}),
            config=config,
        )
        return state["messages"][-1].content

    async def rollback(self, user_id: UUID, session_id: str, message_index: int, new_message: str) -> str | None:
        """时光回溯：回到第 message_index 条消息之前的状态，以 new_message 分叉重跑

        Args:
            message_index: 回滚点（保留前 N 条消息，编辑第 N 条）
            new_message: 编辑后的新消息文本

        Returns:
            新的 AI 回复；找不到对应 checkpoint 返回 None
        """
        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}

        # 遍历 checkpoint 历史（新→旧），找到消息数恰好等于回滚点的快照
        target_config = None
        async for snapshot in self.orchestrator.aget_state_history(config):
            messages = snapshot.values.get("messages", [])
            if len(messages) == message_index:
                target_config = snapshot.config
                break

        if target_config is None:
            return None

        # 从旧 checkpoint 分叉执行（原历史保留，thread 指向新分支）
        state = await self.orchestrator.ainvoke(
            {
                "messages": [HumanMessage(content=new_message)],
                "user_id": str(user_id),
            },
            config=target_config,
        )

        # 分叉后同样可能有中断
        if await self._pending_interrupt(config):
            return ""

        reply = state["messages"][-1].content
        asyncio.create_task(extract_and_save(user_id, new_message, reply))
        return reply

    # ============ 会话管理（全部按 user_id 隔离） ============

    async def list_sessions(self, user_id: UUID) -> list[ChatSession]:
        """当前用户的会话列表（按最近活跃排序）"""
        async with AsyncSessionFactory() as session:
            result = await session.execute(
                select(ChatSession)
                .where(ChatSession.user_id == user_id)
                .order_by(ChatSession.updated_at.desc())
            )
            return list(result.scalars().all())

    async def get_messages(self, user_id: UUID, session_id: str) -> list[dict] | None:
        """获取会话历史消息；会话不属于该用户返回 None"""
        if not await self._owns_session(user_id, session_id):
            return None

        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}
        snapshot = await self.orchestrator.aget_state(config)

        messages = snapshot.values.get("messages", []) if snapshot and snapshot.values else []
        return [
            {
                "role": "user" if isinstance(m, HumanMessage) else "assistant",
                "content": m.content,
            }
            for m in messages
            if isinstance(m, (HumanMessage, AIMessage))
        ]

    async def rename_session(self, user_id: UUID, session_id: str, title: str) -> bool:
        """重命名会话（校验归属）"""
        async with AsyncSessionFactory() as session:
            async with session.begin():
                obj = await session.get(ChatSession, session_id)
                if obj is None or obj.user_id != user_id:
                    return False
                obj.title = title[:200]
                obj.updated_at = datetime.now(timezone.utc)
        return True

    async def delete_session(self, user_id: UUID, session_id: str) -> bool:
        """删除会话：元数据 + checkpointer 中的消息状态（校验归属）"""
        async with AsyncSessionFactory() as session:
            async with session.begin():
                result = await session.execute(
                    delete(ChatSession).where(
                        ChatSession.id == session_id,
                        ChatSession.user_id == user_id,
                    )
                )
                if result.rowcount == 0:
                    return False

        await self._checkpointer.adelete_thread(_thread_id(user_id, session_id))
        logger.info(f"🗑️ 会话已删除: {session_id} (user={user_id})")
        return True

    async def _owns_session(self, user_id: UUID, session_id: str) -> bool:
        async with AsyncSessionFactory() as session:
            obj = await session.get(ChatSession, session_id)
            return obj is not None and obj.user_id == user_id

    async def _touch_session(self, user_id: UUID, session_id: str, first_message: str) -> None:
        """会话存在则刷新活跃时间，不存在则以首条消息创建（标题取前 20 字）"""
        async with AsyncSessionFactory() as session:
            async with session.begin():
                obj = await session.get(ChatSession, session_id)
                if obj is None:
                    session.add(ChatSession(
                        id=session_id,
                        user_id=user_id,
                        title=first_message[:20] or "新会话",
                    ))
                elif obj.user_id == user_id:
                    obj.updated_at = datetime.now(timezone.utc)


# 全局聊天服务实例
_chat_service: CookingChatService | None = None


async def get_chat_service() -> CookingChatService:
    """获取全局聊天服务实例"""
    global _chat_service

    if _chat_service is None:
        _chat_service = CookingChatService()
        await _chat_service.initialize()

    return _chat_service
