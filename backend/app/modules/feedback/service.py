"""
消息反馈服务：提交（upsert）/ 取消 / 按会话查询（全部按 user_id 隔离）
"""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.modules.feedback.models import MessageFeedback

logger = get_logger(__name__)


async def set_feedback(
    user_id: UUID,
    session_id: str,
    user_content: str,
    assistant_content: str,
    rating: int,
    reason: str | None = None,
) -> None:
    """设置反馈：rating 1/-1 upsert（同回答重复反馈视为修改）；0 取消（删除记录）"""
    try:
        await _upsert(user_id, session_id, user_content, assistant_content, rating, reason)
    except IntegrityError:
        # 并发提交（双击/重试）撞上唯一索引：重试一次走 update 分支
        await _upsert(user_id, session_id, user_content, assistant_content, rating, reason)


async def _upsert(
    user_id: UUID,
    session_id: str,
    user_content: str,
    assistant_content: str,
    rating: int,
    reason: str | None,
) -> None:
    async with AsyncSessionFactory() as session:
        async with session.begin():
            existing = await session.scalar(
                select(MessageFeedback).where(
                    MessageFeedback.user_id == user_id,
                    MessageFeedback.session_id == session_id,
                    MessageFeedback.assistant_content == assistant_content,
                )
            )

            if rating == 0:
                if existing:
                    await session.delete(existing)
                return

            if existing:
                existing.rating = rating
                existing.reason = reason
            else:
                session.add(MessageFeedback(
                    user_id=user_id,
                    session_id=session_id,
                    user_content=user_content,
                    assistant_content=assistant_content,
                    rating=rating,
                    reason=reason,
                ))
    logger.info(f"👍👎 反馈: rating={rating} session={session_id} reason={reason or '-'}")


async def list_feedback(user_id: UUID, session_id: str) -> list[MessageFeedback]:
    """会话的全部反馈（前端加载历史时回显状态）"""
    async with AsyncSessionFactory() as session:
        result = await session.scalars(
            select(MessageFeedback).where(
                MessageFeedback.user_id == user_id,
                MessageFeedback.session_id == session_id,
            )
        )
        return list(result.all())
