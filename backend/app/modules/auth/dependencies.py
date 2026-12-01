"""
认证依赖：从 Authorization: Bearer <token> 解析当前用户
"""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.modules.auth.models import User
from app.modules.auth.service import decode_token, get_user_by_id

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    """获取当前登录用户；未登录/无效 token → 401"""
    if credentials is None:
        raise HTTPException(status_code=401, detail="未登录")

    user_id = decode_token(credentials.credentials)
    if user_id is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")

    user = await get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在")

    return user
