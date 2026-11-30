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


async def main():
    """执行入库流程"""
    # HowToCook 数据源路径
    howtocook_root = Path(__file__).resolve().parents[2] / "HowToCook"
    dishes_dir = howtocook_root / "dishes"
    tips_dir = howtocook_root / "tips"

    # 验证路径是否存在
    if not dishes_dir.exists():
        print(f"❌ 菜品目录不存在: {dishes_dir}")
        return

    if not tips_dir.exists():
        print(f"❌ 技巧目录不存在: {tips_dir}")
        return

    print(f"📂 数据源路径:")
    print(f"   菜品: {dishes_dir}")
    print(f"   技巧: {tips_dir}")
    print()

    try:
        # 执行入库
        pipeline, collection_name = await run_full_ingest(
            dishes_dir,
            tips_dir,
            collection_name="cooking_knowledge"
        )

        # 验证入库成功
        print("\n🧪 验证入库效果...")
        test_queries = [
            "红烧肉的做法",
            "怎样快速做饭",
            "食材替代",
            "怎样切菜"
        ]

        for query in test_queries:
            docs = await pipeline.retrieve(query, k=3)
            print(f"\n   查询: '{query}'")
            print(f"   找到 {len(docs)} 个相关文档")
            if docs:
                print(f"   - {docs[0].metadata.get('title')} "
                      f"({docs[0].metadata.get('source')})")

        print("\n✅ 入库完成！")

    except Exception as e:
        print(f"❌ 入库失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
