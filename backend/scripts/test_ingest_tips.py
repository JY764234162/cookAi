"""
完整的入库测试流程（包含环境检查）

使用方法：
    python scripts/test_ingest_tips.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.logging import get_logger
from app.core.config import settings

logger = get_logger(__name__)


async def check_environment():
    """检查环境和依赖"""
    logger.info("🔍 检查环境...")

    # 检查 Python 包
    try:
        import langchain
        import pymilvus
        import sqlalchemy
        logger.info("✅ 依赖包检查通过")
    except ImportError as e:
        logger.error(f"❌ 缺少依赖包: {e}")
        return False

    # 检查 Milvus 连接
    try:
        from pymilvus import MilvusClient
        client = MilvusClient(url=settings.rag.milvus_url)
        logger.info(f"✅ Milvus 连接成功: {settings.rag.milvus_url}")
    except Exception as e:
        logger.error(f"❌ Milvus 连接失败: {e}")
        return False

    # 检查 PostgreSQL 连接
    try:
        from sqlalchemy import text
        from app.infra.database import AsyncSessionFactory

        async with AsyncSessionFactory() as session:
            await session.execute(text("SELECT 1"))
        logger.info(f"✅ PostgreSQL 连接成功: {settings.database.host}:{settings.database.port}")
    except Exception as e:
        logger.error(f"❌ PostgreSQL 连接失败: {e}")
        return False

    # 检查 HowToCook 数据
    howtocook_root = Path(__file__).resolve().parents[3] / "HowToCook"
    tips_dir = howtocook_root / "tips"

    if not tips_dir.exists():
        logger.error(f"❌ 技巧目录不存在: {tips_dir}")
        return False

    tips_count = len(list(tips_dir.rglob("*.md")))
    logger.info(f"✅ 找到 {tips_count} 个技巧文件: {tips_dir}")

    return True


async def main():
    """主入口"""
    logger.info("🚀 CookAI Tips 入库测试")
    logger.info("=" * 50)

    # HowToCook 数据源路径（位于 gitproject 目录下）
    howtocook_root = Path(__file__).resolve().parents[3] / "HowToCook"
    tips_dir = howtocook_root / "tips"

    logger.info("\n📥 开始入库 Tips...")
    logger.info("=" * 50)

    try:
        pipeline = RAGPipeline()

        # 1. 加载技巧
        logger.info("\n1️⃣ 加载技巧文件...")
        tip_parents, tip_children = pipeline.load_tips(tips_dir)

        if not tip_children:
            logger.error("❌ 没有加载到技巧文件")
            return False

        logger.info(f"✅ 加载成功")
        logger.info(f"   父块数（完整技巧）：{len(tip_parents)}")
        logger.info(f"   子块数（切分片段）：{len(tip_children)}")

        # 2. 子块入库 Milvus
        logger.info("\n2️⃣ 入库子块到 Milvus (cooking_tips_test)...")
        collection_name = pipeline.save_child_chunks(
            tip_children,
            collection_name="cooking_tips_test"
        )
        logger.info(f"✅ Milvus 入库成功")

        # 3. 父块入库 PostgreSQL
        logger.info("\n3️⃣ 入库父块到 PostgreSQL...")
        await pipeline.save_tip_parents(tip_parents)
        logger.info(f"✅ PostgreSQL 入库成功")

        # 4. 验证检索
        logger.info("\n4️⃣ 验证检索效果...")
        test_queries = [
            "怎样切菜",
            "如何保存食材",
            "调味技巧",
        ]

        for query in test_queries:
            docs = pipeline.retrieve(
                query,
                k=3,
                collection_name="cooking_tips_test"
            )
            logger.info(f"\n   查询: '{query}'")
            logger.info(f"   找到 {len(docs)} 个相关文档")
            if docs:
                metadata = docs[0].metadata
                logger.info(f"   TOP 1: {metadata.get('tip_title')}")
                logger.info(f"           Section #{metadata.get('section_index')} "
                           f"/ Chunk #{metadata.get('chunk_index')}")
                logger.info(f"           预览: {docs[0].page_content[:100]}...")

        logger.info(f"\n{'=' * 50}")
        logger.info(f"✅ Tips 入库测试完成！")
        logger.info(f"   Collection: cooking_tips_test")
        logger.info(f"   子块总数: {len(tip_children)}")
        logger.info(f"   父块总数: {len(tip_parents)}")
        logger.info(f"   嵌入模型: {settings.rag.embedding_provider}")
        logger.info(f"   检索模式: 混合（稠密 + 稀疏向量）")

        return True

    except Exception as e:
        logger.error(f"\n❌ 入库失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """主入口"""
    logger.info("🚀 CookAI Tips 入库测试")
    logger.info("=" * 50)

    # 1. 环境检查
    if not await check_environment():
        logger.error("\n❌ 环境检查失败，请检查配置")
        sys.exit(1)

    # 2. 执行入库
    if not await ingest_tips():
        logger.error("\n❌ 入库失败")
        sys.exit(1)

    logger.info("\n🎉 所有测试通过！")


if __name__ == "__main__":
    asyncio.run(main())
