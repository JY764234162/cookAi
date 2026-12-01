"""
记忆管理 API（需登录，按用户隔离）
"""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.memory.service import add_memory, delete_memory, list_memories

router = APIRouter(prefix="/api/memory", tags=["memory"])


class MemoryInfo(BaseModel):
    id: str
    category: str
    content: str
    created_at: str


class AddMemoryRequest(BaseModel):
    category: str = Field(default="other", max_length=20)
    content: str = Field(min_length=1, max_length=300)


@router.get("", response_model=list[MemoryInfo])
async def list_api(user: User = Depends(get_current_user)) -> list[MemoryInfo]:
    memories = await list_memories(user.id)
    return [
        MemoryInfo(
            id=str(m.id),
            category=m.category,
            content=m.content,
            created_at=m.created_at.isoformat(),
        )
        for m in memories
    ]


@router.post("", response_model=MemoryInfo)
async def add_api(request: AddMemoryRequest, user: User = Depends(get_current_user)) -> MemoryInfo:
    m = await add_memory(user.id, request.category, request.content.strip())
    return MemoryInfo(
        id=str(m.id),
        category=m.category,
        content=m.content,
        created_at=m.created_at.isoformat(),
    )


@router.delete("/{memory_id}")
async def delete_api(memory_id: UUID, user: User = Depends(get_current_user)) -> dict:
    ok = await delete_memory(user.id, memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail="记忆不存在")
    return {"status": "success"}
