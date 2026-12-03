"""
菜品知识库入库脚本

使用方法：
    python scripts/ingest_recipes.py
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rag import RAGPipeline
from app.core.config import settings
from app.core.logging import get_logger
from app.infra.database import init_db

logger = get_logger(__name__)


async def main():
    """执行入库流程：从 backend/dishes 读取菜品"""
    # 数据源路径
    backend_root = Path(__file__).resolve().parents[1]
    dishes_dir = backend_root / "dishes"

    # 验证路径是否存在
    if not dishes_dir.exists():
        logger.error(f"❌ 菜品目录不存在: {dishes_dir}")
        return False

    logger.info(f"📂 数据源路径:")
    logger.info(f"   菜品: {dishes_dir}")

    try:
        pipeline = RAGPipeline()

        # 1. 加载菜品
        logger.info("\n1️⃣ 加载菜品文件...")
        recipe_parents, recipe_children = pipeline.load_recipes(dishes_dir)

        if not recipe_children:
            logger.error("❌ 没有加载到菜品文件")
            return False

        logger.info(f"✅ 加载成功")
        logger.info(f"   父块数（完整菜品）：{len(recipe_parents)}")
        logger.info(f"   子块数（切分片段）：{len(recipe_children)}")

        # 2. 子块入库 Milvus（collection 名取配置，可用 MILVUS_COLLECTION_NAME 覆盖）
        logger.info("\n2️⃣ 入库子块到 Milvus...")
        collection_name = pipeline.save_child_chunks(
            recipe_children,
            collection_name=settings.rag.collection_name
        )

        # 3. 父块入库 PostgreSQL（先建表：新环境首次运行时不存在）
        logger.info("\n3️⃣ 入库父块到 PostgreSQL...")
        await init_db()
        await pipeline.save_recipe_parents(recipe_parents)

        # 4. 验证检索
        logger.info("\n4️⃣ 验证检索效果...")
        test_queries = [
            "红烧肉的做法",
            "清蒸鱼",
            "炒青菜",
            "馄饨汤"
        ]

        for query in test_queries:
            docs = pipeline.retrieve(
                query,
                k=3,
                collection_name=collection_name
            )
            logger.info(f"\n   查询: '{query}'")
            logger.info(f"   找到 {len(docs)} 个相关文档")
            if docs:
                metadata = docs[0].metadata
                logger.info(f"   TOP 1: {metadata.get('recipe_title')}")
                logger.info(f"           分类: {metadata.get('category')}")
                logger.info(f"           预览: {docs[0].page_content[:100]}...")

        logger.info(f"\n{'=' * 50}")
        logger.info(f"✅ 菜品入库测试完成！")
        logger.info(f"   Collection: {collection_name}")
        logger.info(f"   子块总数: {len(recipe_children)}")
        logger.info(f"   父块总数: {len(recipe_parents)}")
        logger.info(
            "\n⚠️ 注意：入库过程是 drop + 重建 collection，期间检索不可用；"
            "运行中的 backend 持有旧 collection 引用，请重启后再服务：\n"
            "   docker compose restart backend   # 或重启本地 uvicorn 进程"
        )

        return True

    except Exception as e:
        logger.error(f"\n❌ 入库失败: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)

