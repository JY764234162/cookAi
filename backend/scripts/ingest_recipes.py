"""
菜品和技巧知识库入库脚本

使用方法：
    python scripts/ingest_recipes.py
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rag import run_full_ingest
from app.core.logging import get_logger

logger = get_logger(__name__)


async def main():
    """执行入库流程：父块 → PostgreSQL，子块 → Milvus"""
    # HowToCook 数据源路径
    howtocook_root = Path(__file__).resolve().parents[3] / "HowToCook"
    dishes_dir = howtocook_root / "dishes"
    tips_dir = howtocook_root / "tips"

    # 验证路径是否存在
    if not dishes_dir.exists():
        logger.error(f"❌ 菜品目录不存在: {dishes_dir}")
        return

    if not tips_dir.exists():
        logger.error(f"❌ 技巧目录不存在: {tips_dir}")
        return

    logger.info(f"📂 数据源路径:")
    logger.info(f"   菜品: {dishes_dir}")
    logger.info(f"   技巧: {tips_dir}")

    try:
        # 执行入库
        pipeline, collection_name = await run_full_ingest(
            dishes_dir,
            tips_dir,
            collection_name="cooking_knowledge"
        )

        # 验证入库成功
        logger.info("\n🧪 验证入库效果...")
        test_queries = [
            "红烧肉的做法",
            "怎样快速做饭",
            "食材替代",
            "怎样切菜"
        ]

        for query in test_queries:
            docs = pipeline.retrieve(query, k=3)
            logger.info(f"\n   查询: '{query}'")
            logger.info(f"   找到 {len(docs)} 个相关文档")
            if docs:
                logger.info(f"   - {docs[0].metadata.get('recipe_title') or docs[0].metadata.get('tip_title')} "
                            f"({docs[0].metadata.get('source')})")

        logger.info("\n✅ 入库完成！")

    except Exception as e:
        logger.error(f"❌ 入库失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())

