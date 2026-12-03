"""
FastAPI 主应用入口
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import get_logger
from app.infra.database import init_db, close_db
from app.modules.cook_chat.router import router as cook_chat_router
from app.modules.auth.router import router as auth_router
from app.modules.memory.router import router as memory_router
from app.modules.feedback.router import router as feedback_router
from app.rag import RAGPipeline

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动事件
    logger.info("🚀 应用启动中...")

    # 安全检查：JWT 密钥必须显式配置（默认值已在仓库公开，使用它等于不设防）
    if not settings.jwt.secret_key:
        raise RuntimeError(
            "JWT_SECRET_KEY 未配置：请在 backend/.env 中设置强随机密钥"
            "（生成：openssl rand -hex 32）"
        )

    try:
        # 初始化数据库
        await init_db()

        # 初始化 RAG 检索器
        from app.rag import get_retriever
        await get_retriever()
        logger.info("✅ RAG 检索器已初始化")

        # 初始化聊天服务（含主 Agent 编排器）
        from app.modules.cook_chat.service import get_chat_service
        await get_chat_service()
        logger.info("✅ 主 Agent 已初始化")

        logger.info("✅ 应用启动完成！")

    except Exception as e:
        logger.error(f"❌ 应用启动失败: {e}")
        raise

    yield

    # 关闭事件
    logger.info("🛑 应用关闭中...")
    from app.modules.cook_chat.service import get_chat_service
    service = await get_chat_service()
    await service.close()
    await close_db()
    logger.info("✅ 应用已关闭")


def create_app() -> FastAPI:
    """创建 FastAPI 应用"""
    app = FastAPI(
        title=settings.app.name,
        description="基于RAG的厨房AI助手",
        version="0.1.0",
        lifespan=lifespan
    )

    # 添加 CORS 中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 包含路由
    app.include_router(auth_router)
    app.include_router(cook_chat_router)
    app.include_router(memory_router)
    app.include_router(feedback_router)

    # 根路由
    @app.get("/")
    async def root():
        return {
            "message": "欢迎使用 CookAI 烹饪助手",
            "docs": "/docs",
            "version": "0.1.0"
        }

    @app.get("/api/health")
    async def health():
        return {"status": "healthy"}

    return app


# 创建应用实例
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=settings.app.host,
        port=settings.app.port,
        log_level=settings.logging.level.lower()
    )
