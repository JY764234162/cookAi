"""
通用 SQLAlchemy 基类和 Mixin
"""
from sqlalchemy import Column, Integer, DateTime, func
from sqlalchemy.orm import declarative_base
from datetime import datetime


Base = declarative_base()


class CreateAtMixin:
    """创建时间 Mixin"""
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class TimestampMixin:
    """时间戳 Mixin"""
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class IDMixin:
    """ID Mixin"""
    id = Column(Integer, primary_key=True, autoincrement=True)
