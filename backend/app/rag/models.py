"""
RAG 数据模型：父知识块存储

表名支持 RAG_TABLE_SUFFIX 环境变量后缀（导入时生效），
用于多套 embedding 数据并存（如 recipe_chunks_dashscope），互不影响。
"""
import os
from uuid import UUID
from sqlalchemy import BigInteger, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin

_TABLE_SUFFIX = os.getenv("RAG_TABLE_SUFFIX", "")


class RecipeChunk(Base, CreateAtMixin):
    """菜品知识块（父块）- 完整菜品内容存储"""

    __tablename__ = f"recipe_chunks{_TABLE_SUFFIX}"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
    )
    recipe_id: Mapped[str] = mapped_column(String(300), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(100))
    difficulty: Mapped[str] = mapped_column(String(50), nullable=True)
    calories: Mapped[str] = mapped_column(String(100), nullable=True)
    content: Mapped[str] = mapped_column(Text)  # 完整菜品内容


class TipChunk(Base, CreateAtMixin):
    """技巧知识块（父块）- 完整技巧内容存储"""

    __tablename__ = f"tip_chunks{_TABLE_SUFFIX}"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
    )
    tip_id: Mapped[str] = mapped_column(String(300), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(100))
    content: Mapped[str] = mapped_column(Text)  # 完整技巧内容
