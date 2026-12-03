"""
烹饪聊天服务（会话状态由 PostgreSQL checkpointer 持久化，按用户隔离）
"""
import asyncio
import json
from datetime import datetime, timezone
from uuid import UUID

from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage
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


# 删除标记消息：被删问答对的原位置留下的占位（content 为删除条数）
DELETION_MARKER_NAME = "__deletion__"

# token 用量哨兵：流末尾追加 "\x00{json}"，前端据此分离正文与用量
USAGE_SENTINEL = "\x00"

# 后台图执行任务引用（防止被 GC 回收）
_background_tasks: set[asyncio.Task] = set()


def _spawn(coro) -> None:
    """启动独立后台任务：与 HTTP 连接解耦，客户端断开也继续执行"""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


class _ActiveStream:
    """进行中的流式生成：buffer 累积已生成内容，支持多订阅者广播（断点续流）"""

    def __init__(self):
        self.buffer = ""
        self.subscribers: list[asyncio.Queue] = []
        self.done = False

    def subscribe(self) -> asyncio.Queue:
        """新订阅者：先补发已有内容（可能为空串，作为"流活跃"信号），完成后发 None"""
        q: asyncio.Queue = asyncio.Queue()
        q.put_nowait(self.buffer)
        if self.done:
            q.put_nowait(None)
        else:
            self.subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        if q in self.subscribers:
            self.subscribers.remove(q)

    def publish(self, chunk: str) -> None:
        self.buffer += chunk
        for q in self.subscribers:
            q.put_nowait(chunk)

    def finish(self) -> None:
        self.done = True
        for q in self.subscribers:
            q.put_nowait(None)
        self.subscribers.clear()


class CookingChatService:
    """烹饪聊天服务"""

    def __init__(self):
        self.orchestrator = None
        self._checkpointer = None
        self._checkpointer_cm = None
        self._active_streams: dict[str, _ActiveStream] = {}  # thread_id -> 进行中的生成
        self._thread_locks: dict[str, asyncio.Lock] = {}  # thread_id -> 图执行串行锁

    def _get_thread_lock(self, thread_key: str) -> asyncio.Lock:
        """同一会话的图执行串行化（并发写同一 checkpoint 会互相覆盖状态）"""
        lock = self._thread_locks.get(thread_key)
        if lock is None:
            lock = asyncio.Lock()
            self._thread_locks[thread_key] = lock
        return lock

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
            async with self._get_thread_lock(config["configurable"]["thread_id"]):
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
            return "抱歉，我处理时出了问题，请稍后再试。"

    def _start_graph(self, inputs: dict, config: dict, user_id: UUID, user_message: str) -> _ActiveStream:
        """启动图执行（独立后台任务 + 广播流）：与 HTTP 连接解耦，
        客户端断开不影响执行，刷新后可通过 resume_stream 断点续流。"""
        thread_key = config["configurable"]["thread_id"]
        stream = _ActiveStream()
        self._active_streams[thread_key] = stream

        async def run_graph():
            try:
                # 同一会话的图执行串行：并发写同一 checkpoint 会互相覆盖状态
                async with self._get_thread_lock(thread_key):
                    yielded = False
                    last_usage = None
                    async for event in self.orchestrator.astream_events(
                        inputs, config=config, version="v2",
                    ):
                        if event["event"] == "on_chat_model_end":
                            # 记录最近一次 LLM 调用的 token 用量（最后一次即生成节点）；
                            # nostream 的内部调用（意图识别/记忆提取）不计入——否则 interrupt
                            # 挂起时 buffer 只剩哨兵，会被误判为有正文输出
                            if "nostream" in event.get("tags", []):
                                continue
                            usage = getattr(event["data"].get("output"), "usage_metadata", None)
                            if usage:
                                last_usage = usage
                            continue
                        if event["event"] != "on_chat_model_stream":
                            continue
                        if "nostream" in event.get("tags", []):
                            continue  # 意图分类等结构化输出不流给前端

                        chunk = event["data"]["chunk"]
                        if chunk.content:
                            yielded = True
                            stream.publish(chunk.content)

                    # fallback 等不经过 LLM 的节点没有流事件，结束后补发最终消息
                    # 注意查 thread 最新 state（rollback 传入的是带 checkpoint_id 的旧快照 config）
                    if not yielded:
                        thread_config = {"configurable": {"thread_id": thread_key}}
                        snapshot = await self.orchestrator.aget_state(thread_config)
                        messages = snapshot.values.get("messages", []) if snapshot.values else []
                        if messages and isinstance(messages[-1], AIMessage):
                            stream.publish(messages[-1].content)

                    # 流末尾追加 token 用量（哨兵 + JSON），前端分离显示
                    if last_usage:
                        stream.publish(USAGE_SENTINEL + json.dumps({
                            "input_tokens": last_usage["input_tokens"],
                            "output_tokens": last_usage["output_tokens"],
                        }))

            except Exception as e:
                logger.error(f"图执行失败: {e}")
                stream.publish("抱歉，我处理时出了问题，请稍后再试。")
            finally:
                stream.finish()
                # 同会话连发时注册表可能已被新流覆盖，只清理自己的 entry
                if self._active_streams.get(thread_key) is stream:
                    self._active_streams.pop(thread_key, None)
                reply_text = stream.buffer.split(USAGE_SENTINEL)[0].strip()
                if reply_text:
                    # 记忆提取只用正文；interrupt 挂起等无正文场景不提取
                    # （否则用户尚未确认，偏好就被自动提取入库，绕过人工确认）
                    _spawn(extract_and_save(user_id, user_message, reply_text))

        _spawn(run_graph())
        return stream

    async def _consume(self, stream: _ActiveStream):
        """消费广播流：补发存量 + 实时增量；消费者断开时退订（不影响生成）"""
        q = stream.subscribe()
        try:
            while True:
                item = await q.get()
                if item is None:
                    break
                yield item
        finally:
            stream.unsubscribe(q)

    async def resume_stream(self, user_id: UUID, session_id: str):
        """断点续流：会话有正在进行的生成时返回消费生成器，否则 None"""
        thread_key = _thread_id(user_id, session_id)
        stream = self._active_streams.get(thread_key)
        if stream is None:
            return None
        return self._consume(stream)

    async def chat_stream(self, user_message: str, user_id: UUID, session_id: str):
        """流式处理：逐 token yield LLM 输出（意图分类等内部调用带 nostream 标签，不转发）"""
        try:
            await self._touch_session(user_id, session_id, user_message)
            config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}
            inputs = {
                "messages": [HumanMessage(content=user_message)],
                "user_id": str(user_id),
            }
            stream = self._start_graph(inputs, config, user_id, user_message)
            async for chunk in self._consume(stream):
                yield chunk
        except Exception as e:
            logger.error(f"流式聊天失败: {e}")
            yield "抱歉，我处理时出了问题，请稍后再试。"

    async def _pending_interrupt(self, config: dict) -> dict | None:
        """检查图是否处于中断状态，返回 interrupt 携带的 payload"""
        snapshot = await self.orchestrator.aget_state(config)
        interrupts = getattr(snapshot, "interrupts", None) or ()
        return interrupts[0].value if interrupts else None

    async def get_pending_interrupt(self, user_id: UUID, session_id: str) -> dict | None:
        """对外：查询会话是否有待确认的中断（前端流结束后轮询）"""
        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}
        return await self._pending_interrupt(config)

    async def resume(
        self,
        user_id: UUID,
        session_id: str,
        approved: bool,
        content: str | None = None,
        category: str | None = None,
    ) -> str:
        """恢复中断的图：Command(resume=...) 传回用户决定，返回最终 AI 回复。
        content/category 为用户确认时看到的内容，remember 节点以此为准写入。"""
        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}
        async with self._get_thread_lock(config["configurable"]["thread_id"]):
            state = await self.orchestrator.ainvoke(
                Command(resume={"approved": approved, "content": content, "category": category}),
                config=config,
            )
        return state["messages"][-1].content

    async def find_rollback_config(self, user_id: UUID, session_id: str, message_index: int) -> dict | None:
        """时光回溯：找到「第 message_index 条消息之前」的历史 checkpoint config"""
        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}

        # 遍历 checkpoint 历史（新→旧），找到消息数恰好等于回滚点的快照
        async for snapshot in self.orchestrator.aget_state_history(config):
            messages = snapshot.values.get("messages", [])
            if len(messages) == message_index:
                return snapshot.config

        return None

    async def rollback_stream(self, user_id: UUID, session_id: str, target_config: dict, new_message: str):
        """从旧 checkpoint 分叉，以 new_message 流式重跑（原历史保留，thread 指向新分支）"""
        inputs = {
            "messages": [HumanMessage(content=new_message)],
            "user_id": str(user_id),
        }
        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}
        stream = self._start_graph(inputs, target_config, user_id, new_message)
        async for chunk in self._consume(stream):
            yield chunk

    async def delete_messages(
        self,
        user_id: UUID,
        session_id: str,
        pairs: list[dict],
    ) -> int:
        """按问答对删除消息，并在原位置留下「你删除了 x 条消息」标记

        实现：每组第一条消息用同 id 的标记消息**原地替换**（add_messages 同 id 为替换语义，
        位置不变），组内其余消息用 RemoveMessage 删除。
        标记消息：HumanMessage(name="__deletion__", content=删除条数)。
        """
        if not await self._owns_session(user_id, session_id):
            return 0

        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}
        snapshot = await self.orchestrator.aget_state(config)
        messages = snapshot.values.get("messages", []) if snapshot.values else []

        updates: list = []
        used_ids: set[str] = set()
        removed_count = 0

        for pair in pairs:
            user_content = pair.get("user_content")
            assistant_content = pair.get("assistant_content")

            # 匹配一组消息（问题 + 紧随的答案；或落单的一条）
            group: list = []
            if user_content:
                for idx, m in enumerate(messages):
                    if (
                        isinstance(m, HumanMessage)
                        and getattr(m, "name", None) != DELETION_MARKER_NAME
                        and m.content == user_content
                        and m.id not in used_ids
                    ):
                        group.append(m)
                        if idx + 1 < len(messages):
                            nxt = messages[idx + 1]
                            if isinstance(nxt, AIMessage) and (
                                assistant_content is None or nxt.content == assistant_content
                            ):
                                group.append(nxt)
                        break

            if not group and assistant_content:
                for m in messages:
                    if (
                        isinstance(m, AIMessage)
                        and m.content == assistant_content
                        and m.id not in used_ids
                    ):
                        group.append(m)
                        break

            if not group:
                continue

            used_ids.update(m.id for m in group)
            # 第一条 → 同 id 替换为删除标记（保持原位）；其余 → 删除
            updates.append(HumanMessage(
                id=group[0].id,
                content=str(len(group)),
                name=DELETION_MARKER_NAME,
            ))
            updates.extend(RemoveMessage(id=m.id) for m in group[1:])
            removed_count += len(group)

        if updates:
            async with self._get_thread_lock(config["configurable"]["thread_id"]):
                await self.orchestrator.aupdate_state(config, {"messages": updates})
            logger.info(f"🗑️ 已删除 {removed_count} 条消息并留下标记 (session={session_id})")

        return removed_count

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

    async def get_messages(
        self,
        user_id: UUID,
        session_id: str,
        limit: int = 10,
        before: int = 0,
    ) -> dict | None:
        """分页获取会话历史（从尾部往前翻页）

        Args:
            limit: 每页条数
            before: 从末尾跳过的条数（已加载的历史条数）

        Returns:
            {messages, total, start, has_more}；会话不属于该用户返回 None
        """
        if not await self._owns_session(user_id, session_id):
            return None

        config = {"configurable": {"thread_id": _thread_id(user_id, session_id)}}
        snapshot = await self.orchestrator.aget_state(config)
        messages = snapshot.values.get("messages", []) if snapshot and snapshot.values else []

        total = len(messages)
        end = max(0, total - before)
        start = max(0, end - limit)
        page = messages[start:end]

        return {
            "messages": [
                {
                    "role": (
                        "marker"
                        if getattr(m, "name", None) == DELETION_MARKER_NAME
                        else ("user" if isinstance(m, HumanMessage) else "assistant")
                    ),
                    "content": m.content,
                    # AI 消息附带 token 用量（checkpoint 中持久化的 usage_metadata）
                    "usage": (
                        {
                            "input_tokens": m.usage_metadata["input_tokens"],
                            "output_tokens": m.usage_metadata["output_tokens"],
                        }
                        if isinstance(m, AIMessage) and m.usage_metadata
                        else None
                    ),
                }
                for m in page
                if isinstance(m, (HumanMessage, AIMessage))
            ],
            "total": total,
            "start": start,  # 本页首条在完整列表中的全局索引
            "has_more": start > 0,
        }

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
