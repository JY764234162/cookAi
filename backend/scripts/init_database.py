"""
初始化 CookAI 数据库表

使用方法：
    python scripts/init_database.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.logging import get_logger
from app.common.models import Base
from app.infra.database import AsyncSessionFactory, engine

logger = get_logger(__name__)


async def init_database():
    """初始化所有表"""
    logger.info("🔧 初始化 CookAI 数据库...")

    try:
        # 创建所有表
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        logger.info("✅ 数据库表创建成功")
        logger.info("   - recipe_chunks")
        logger.info("   - tip_chunks")

        return True

    except Exception as e:
        logger.error(f"❌ 数据库初始化失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    logger.info("🚀 CookAI 数据库初始化")
    logger.info("=" * 50)

    # 检查数据库连接
    logger.info("\n🔍 检查数据库连接...")
    try:
        from sqlalchemy import text
        async with AsyncSessionFactory() as session:
            await session.execute(text("SELECT 1"))
        logger.info("✅ 数据库连接成功")
    except Exception as e:
        logger.error(f"❌ 数据库连接失败: {e}")
        logger.error("   请确保 PostgreSQL 已启动，cookai 数据库已创建")
        logger.error("   运行: bash scripts/init_db.sh")
        sys.exit(1)

    # 初始化表
    if not await init_database():
        sys.exit(1)

    logger.info(f"\n{'=' * 50}")
    logger.info("✅ 初始化完成！")
    logger.info("   现在可以运行: python scripts/test_ingest_tips.py")


if __name__ == "__main__":
    asyncio.run(main())
