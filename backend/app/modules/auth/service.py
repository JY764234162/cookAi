"""
认证服务：密码哈希（argon2，pwdlib）+ JWT
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from sqlalchemy import select

from app.core.config import settings
from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.modules.auth.models import User

logger = get_logger(__name__)

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except Exception:
        return False


def create_token(user_id: UUID) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(days=settings.jwt.expire_days),
    }
    return jwt.encode(payload, settings.jwt.secret_key, algorithm="HS256")


def decode_token(token: str) -> UUID | None:
    """解析 JWT，返回 user_id；无效返回 None"""
    try:
        payload = jwt.decode(token, settings.jwt.secret_key, algorithms=["HS256"])
        return UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


async def register(username: str, password: str, nickname: str = "") -> User | None:
    """注册；用户名已存在返回 None"""
    async with AsyncSessionFactory() as session:
        async with session.begin():
            exists = await session.scalar(
                select(User).where(User.username == username)
            )
            if exists:
                return None
            user = User(
                username=username,
                password_hash=hash_password(password),
                nickname=nickname or username,
            )
            session.add(user)
            await session.flush()
            return user


async def authenticate(username: str, password: str) -> User | None:
    """登录校验；失败返回 None"""
    async with AsyncSessionFactory() as session:
        user = await session.scalar(select(User).where(User.username == username))
        if user is None or not verify_password(password, user.password_hash):
            return None
        return user


async def get_user_by_id(user_id: UUID) -> User | None:
    async with AsyncSessionFactory() as session:
        return await session.get(User, user_id)
