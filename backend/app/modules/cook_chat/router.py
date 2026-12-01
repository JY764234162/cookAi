"""
烹饪聊天 API 路由
"""
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.modules.cook_chat.service import get_chat_service
from app.core.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/cook-chat", tags=["cook-chat"])


class ChatRequest(BaseModel):
    """聊天请求"""
    message: str
    session_id: str = "default"
    stream: bool = False


class ChatResponse(BaseModel):
    """聊天响应"""
    reply: str
    status: str = "success"


@router.post("/message", response_model=ChatResponse)
async def send_message(request: ChatRequest) -> ChatResponse:
    """
    发送聊天消息

    Args:
        request: 聊天请求

    Returns:
        AI 回复
    """
    if not request.message.strip():
        return ChatResponse(reply="请输入问题", status="error")

    try:
        service = await get_chat_service()
        reply = await service.chat(request.message, thread_id=request.session_id)

        return ChatResponse(reply=reply, status="success")

    except Exception as e:
        logger.error(f"聊天请求处理失败: {e}")
        return ChatResponse(
            reply=f"处理失败: {str(e)}",
            status="error"
        )


@router.post("/message/stream")
async def stream_message(request: ChatRequest):
    """
    流式发送聊天消息（SSE）

    Args:
        request: 聊天请求

    Returns:
        StreamingResponse
    """
    if not request.message.strip():
        return StreamingResponse(
            _empty_stream(),
            media_type="text/event-stream"
        )

    try:
        service = await get_chat_service()

        async def event_generator():
            async for chunk in service.chat_stream(request.message, thread_id=request.session_id):
                # SSE 格式: data: <content>\n\n
                yield f"data: {chunk}\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream"
        )

    except Exception as e:
        logger.error(f"流式聊天失败: {e}")

        async def error_generator():
            yield f"data: {str(e)}\n\n"

        return StreamingResponse(
            error_generator(),
            media_type="text/event-stream"
        )


@router.get("/health")
async def health_check() -> dict:
    """健康检查"""
    return {"status": "healthy", "service": "cook-chat"}


async def _empty_stream():
    """空流"""
    yield ""
