"""
消息反馈 API（需登录，按用户隔离）
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.feedback.service import list_feedback, set_feedback

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


class FeedbackRequest(BaseModel):
    """提交反馈：rating 1=👍 / -1=👎 / 0=取消"""
    session_id: str
    user_content: str = Field(max_length=4000)
    assistant_content: str = Field(max_length=20000)
    rating: int = Field(ge=-1, le=1)
    reason: str | None = Field(default=None, max_length=500)


@router.post("")
async def submit_feedback(
    request: FeedbackRequest,
    user: User = Depends(get_current_user),
) -> dict:
    await set_feedback(
        user.id,
        request.session_id,
        request.user_content,
        request.assistant_content,
        request.rating,
        request.reason,
    )
    return {"status": "success"}


@router.get("")
async def get_feedback(
    session_id: str,
    user: User = Depends(get_current_user),
) -> list[dict]:
    items = await list_feedback(user.id, session_id)
    return [
        {
            "assistant_content": f.assistant_content,
            "rating": f.rating,
            "reason": f.reason,
        }
        for f in items
    ]
