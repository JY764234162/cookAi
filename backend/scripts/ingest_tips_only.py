"""
技巧知识库入库测试脚本（仅入库 tips）

使用方法：
    python scripts/ingest_tips_only.py
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rag.pipeline import RAGPipeline
from app.core.logging import get_logger

logger = get_logger(__name__)


async def main():
    """执行 tips 入库流程"""
    # HowToCook 数据源路径
    howtocook_root = Path(__file__).resolve().parents[2] / "HowToCook"
    tips_dir = howtocook_root / "tips"

    # 验证路径是否存在
    if not tips_dir.exists():
        logger.error(f"❌ 技巧目录不存在: {tips_dir}")
        return

    logger.info(f"📂 数据源路径: {tips_dir}")
    logger.info(f"⚙️  开始入库 tips...")

    try:
        pipeline = RAGPipeline()

        # 1. 加载技巧，分离父子块
        tip_parents, tip_children = pipeline.load_tips(tips_dir)

        if not tip_children:
            logger.error("❌ 没有加载到技巧文件")
            return

        logger.info(f"\n📊 加载统计:")
        logger.info(f"   父块数：{len(tip_parents)}")
        logger.info(f"   子块数：{len(tip_children)}")

        # 2. 子块入库到 Milvus（混合检索）
        logger.info(f"\n🔄 入库子块到 Milvus...")
        collection_name = pipeline.save_child_chunks(tip_children, collection_name="cooking_tips_test")

        # 3. 父块入库到 PostgreSQL
        logger.info(f"\n🔄 入库父块到 PostgreSQL...")
        await pipeline.save_tip_parents(tip_parents)

        # 4. 验证检索效果
        logger.info(f"\n🧪 验证检索效果...")
        test_queries = [
            "怎样切菜",
            "如何保存食材",
            "调味技巧",
        ]

        for query in test_queries:
            docs = pipeline.retrieve(query, k=3, collection_name="cooking_tips_test")
            logger.info(f"\n   查询: '{query}'")
            logger.info(f"   找到 {len(docs)} 个相关文档")
            if docs:
                logger.info(f"   - {docs[0].metadata.get('tip_title')} "
                           f"(section_index: {docs[0].metadata.get('section_index')}, "
                           f"chunk_index: {docs[0].metadata.get('chunk_index')})")

        logger.info(f"\n✅ Tips 入库完成！")
        logger.info(f"   Collection: cooking_tips_test")
        logger.info(f"   子块总数: {len(tip_children)}")
        logger.info(f"   父块总数: {len(tip_parents)}")

    except Exception as e:
        logger.error(f"❌ 入库失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
