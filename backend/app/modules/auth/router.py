"""
认证 API：注册 / 登录 / 当前用户
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.auth.service import authenticate, create_token, register

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=100)
    nickname: str = Field(default="", max_length=50)


class LoginRequest(BaseModel):
    username: str
    password: str


class AuthResponse(BaseModel):
    token: str
    user: "UserInfo"


class UserInfo(BaseModel):
    id: str
    username: str
    nickname: str


def _user_info(user: User) -> UserInfo:
    return UserInfo(id=str(user.id), username=user.username, nickname=user.nickname)


@router.post("/register", response_model=AuthResponse)
async def register_api(request: RegisterRequest) -> AuthResponse:
    user = await register(request.username, request.password, request.nickname)
    if user is None:
        raise HTTPException(status_code=409, detail="用户名已存在")
    return AuthResponse(token=create_token(user.id), user=_user_info(user))


@router.post("/login", response_model=AuthResponse)
async def login_api(request: LoginRequest) -> AuthResponse:
    user = await authenticate(request.username, request.password)
    if user is None:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return AuthResponse(token=create_token(user.id), user=_user_info(user))


@router.get("/me", response_model=UserInfo)
async def me_api(user: User = Depends(get_current_user)) -> UserInfo:
    return _user_info(user)
