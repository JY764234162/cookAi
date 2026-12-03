"""
消息反馈模型：用户对 AI 回答的 👍/👎（bad case 收集，反哺评测数据集）
"""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import String, Text, SmallInteger, DateTime, ForeignKey, Index, column, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base


class MessageFeedback(Base):
    """单条 AI 回答的用户反馈（问答内容存快照，导出评测时不依赖 checkpoint）"""

    __tablename__ = "message_feedback"
    # 同一用户对同一回答只有一条反馈（md5 表达式索引：text 列直接建 btree 有长度上限）
    __table_args__ = (
        Index(
            "uq_feedback_per_message",
            "user_id",
            "session_id",
            func.md5(column("assistant_content")),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id"), index=True
    )
    session_id: Mapped[str] = mapped_column(String(100), index=True)
    user_content: Mapped[str] = mapped_column(Text)       # 用户提问快照
    assistant_content: Mapped[str] = mapped_column(Text)  # AI 回答快照（反馈定位键）
    rating: Mapped[int] = mapped_column(SmallInteger)     # 1=👍 / -1=👎
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)  # 点踩原因（可选）
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
