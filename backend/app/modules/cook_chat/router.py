"""
烹饪聊天 API 路由（全部需登录，按用户隔离）
"""
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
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
async def send_message(
    request: ChatRequest,
    user: User = Depends(get_current_user),
) -> ChatResponse:
    """发送聊天消息"""
    if not request.message.strip():
        return ChatResponse(reply="请输入问题", status="error")

    try:
        service = await get_chat_service()
        reply = await service.chat(request.message, user_id=user.id, session_id=request.session_id)
        return ChatResponse(reply=reply, status="success")

    except Exception as e:
        logger.error(f"聊天请求处理失败: {e}")
        return ChatResponse(reply="抱歉，我处理时出了问题，请稍后再试。", status="error")


@router.post("/message/stream")
async def stream_message(
    request: ChatRequest,
    user: User = Depends(get_current_user),
):
    """流式发送聊天消息（裸文本流，fetch + ReadableStream 读取）"""
    if not request.message.strip():
        return StreamingResponse(
            _empty_stream(),
            media_type="text/plain; charset=utf-8"
        )

    try:
        service = await get_chat_service()

        async def stream_generator():
            # 裸文本流：直接输出 LLM chunk，前端 fetch + ReadableStream 读取
            async for chunk in service.chat_stream(
                request.message, user_id=user.id, session_id=request.session_id
            ):
                yield chunk

        return StreamingResponse(
            stream_generator(),
            media_type="text/plain; charset=utf-8",
        )

    except Exception as e:
        logger.error(f"流式聊天失败: {e}")

        async def error_generator():
            yield "抱歉，我处理时出了问题，请稍后再试。"

        return StreamingResponse(
            error_generator(),
            media_type="text/plain; charset=utf-8"
        )


@router.get("/health")
async def health_check() -> dict:
    """健康检查（无需登录）"""
    return {"status": "healthy", "service": "cook-chat"}


@router.post("/sessions/{session_id}/stream-resume")
async def stream_resume(
    session_id: str,
    user: User = Depends(get_current_user),
):
    """断点续流：会话有正在进行的生成时，先补发已生成内容再实时接续；否则 204"""
    service = await get_chat_service()
    gen = await service.resume_stream(user.id, session_id)
    if gen is None:
        return Response(status_code=204)

    return StreamingResponse(gen, media_type="text/plain; charset=utf-8")


# ============ 中断（Human-in-the-loop）============


class ResumeRequest(BaseModel):
    """中断恢复请求"""
    session_id: str
    approved: bool
    # remember 中断时前端回传用户确认的内容，保证写入与确认一致
    content: str | None = None
    category: str | None = None


@router.get("/sessions/{session_id}/pending-interrupt")
async def pending_interrupt(
    session_id: str,
    user: User = Depends(get_current_user),
) -> dict:
    """查询会话是否有待确认的中断（前端流式结束后轮询）"""
    service = await get_chat_service()
    payload = await service.get_pending_interrupt(user.id, session_id)
    return {"interrupted": payload is not None, "payload": payload}


@router.post("/message/resume", response_model=ChatResponse)
async def resume_message(
    request: ResumeRequest,
    user: User = Depends(get_current_user),
) -> ChatResponse:
    """恢复中断的图执行（Command(resume=...)）"""
    service = await get_chat_service()
    reply = await service.resume(
        user.id, request.session_id, request.approved,
        content=request.content, category=request.category,
    )
    return ChatResponse(reply=reply, status="success")


# ============ 时光回溯 ============


class MessagePair(BaseModel):
    """问答对（删除单位；落单消息只填其一）"""
    user_content: str | None = None
    assistant_content: str | None = None


class DeleteMessagesRequest(BaseModel):
    """按问答对批量删除消息"""
    pairs: list[MessagePair]


@router.post("/sessions/{session_id}/delete-messages")
async def delete_messages(
    session_id: str,
    request: DeleteMessagesRequest,
    user: User = Depends(get_current_user),
) -> dict:
    """按问答对删除消息（一次必须是完整问答对）"""
    service = await get_chat_service()
    removed = await service.delete_messages(
        user.id, session_id, [p.model_dump() for p in request.pairs]
    )
    return {"status": "success", "removed": removed}


class RollbackRequest(BaseModel):
    """回溯请求：回到第 message_index 条消息前，以 new_message 重新对话"""
    message_index: int
    new_message: str


@router.post("/sessions/{session_id}/rollback/stream")
async def rollback_session_stream(
    session_id: str,
    request: RollbackRequest,
    user: User = Depends(get_current_user),
):
    """编辑历史消息并从该 checkpoint 分叉流式重跑（裸文本流）"""
    if not request.new_message.strip():
        raise HTTPException(status_code=400, detail="消息不能为空")

    service = await get_chat_service()
    target_config = await service.find_rollback_config(
        user.id, session_id, request.message_index
    )
    if target_config is None:
        raise HTTPException(status_code=404, detail="找不到对应的对话节点")

    async def stream_generator():
        async for chunk in service.rollback_stream(
            user.id, session_id, target_config, request.new_message.strip()
        ):
            yield chunk

    return StreamingResponse(
        stream_generator(),
        media_type="text/plain; charset=utf-8",
    )


# ============ 会话管理 ============


class SessionInfo(BaseModel):
    """会话信息"""
    id: str
    title: str
    created_at: str
    updated_at: str


class RenameRequest(BaseModel):
    """重命名会话请求"""
    title: str


@router.get("/sessions", response_model=list[SessionInfo])
async def list_sessions(user: User = Depends(get_current_user)) -> list[SessionInfo]:
    """当前用户的会话列表（按最近活跃排序）"""
    service = await get_chat_service()
    sessions = await service.list_sessions(user.id)
    return [
        SessionInfo(
            id=s.id,
            title=s.title,
            created_at=s.created_at.isoformat(),
            updated_at=s.updated_at.isoformat(),
        )
        for s in sessions
    ]


@router.get("/sessions/{session_id}/messages")
async def get_session_messages(
    session_id: str,
    limit: int = 10,
    before: int = 0,
    user: User = Depends(get_current_user),
) -> dict:
    """分页获取会话历史（从尾部往前：limit 每页条数，before 从末尾跳过的条数）"""
    service = await get_chat_service()
    result = await service.get_messages(user.id, session_id, limit=limit, before=before)
    if result is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"session_id": session_id, **result}


@router.patch("/sessions/{session_id}")
async def rename_session(
    session_id: str,
    request: RenameRequest,
    user: User = Depends(get_current_user),
) -> dict:
    """重命名会话（校验归属）"""
    if not request.title.strip():
        raise HTTPException(status_code=400, detail="标题不能为空")

    service = await get_chat_service()
    ok = await service.rename_session(user.id, session_id, request.title.strip())
    if not ok:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"status": "success"}


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    user: User = Depends(get_current_user),
) -> dict:
    """删除会话（含消息历史，校验归属）"""
    service = await get_chat_service()
    ok = await service.delete_session(user.id, session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"status": "success"}


async def _empty_stream():
    """空流"""
    yield ""
