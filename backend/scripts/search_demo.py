"""
RAG 检索效果 Demo

使用方法：
    # 单次查询
    python scripts/search_demo.py "红烧肉的做法"

    # 指定 top-k
    python scripts/search_demo.py "红烧肉的做法" -k 5

    # 交互模式（不带参数，循环输入查询，输入 q 退出）
    python scripts/search_demo.py
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rag import RAGPipeline

COLLECTION = "cooking_knowledge"


def show_results(query: str, docs: list):
    print(f"\n{'─' * 60}")
    print(f"🔍 查询: {query}    命中 {len(docs)} 条")
    print(f"{'─' * 60}")
    if not docs:
        print("   (无结果)")
        return
    for i, doc in enumerate(docs, 1):
        m = doc.metadata
        title = m.get("recipe_title") or m.get("tip_title") or "未知"
        print(f"\n#{i} 《{title}》")
        print(f"   分类: {m.get('category')} | 来源: {m.get('source')}"
              f" | section#{m.get('section_index')} chunk#{m.get('chunk_index')}")
        preview = doc.page_content.strip().replace("\n", " ")
        print(f"   内容: {preview[:150]}{'...' if len(preview) > 150 else ''}")
    print()


def main():
    parser = argparse.ArgumentParser(description="CookAI RAG 检索 Demo")
    parser.add_argument("query", nargs="?", help="查询文本（不传则进入交互模式）")
    parser.add_argument("-k", type=int, default=3, help="召回数量，默认 3")
    args = parser.parse_args()

    print("⏳ 初始化 RAG Pipeline...")
    pipeline = RAGPipeline()
    print(f"✅ 就绪 (collection: {COLLECTION}, k={args.k})\n")

    if args.query:
        docs = pipeline.retrieve(args.query, k=args.k, collection_name=COLLECTION)
        show_results(args.query, docs)
        return

    # 交互模式
    print("💬 交互模式：输入查询回车检索，输入 q 退出")
    while True:
        try:
            query = input("\n查询> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n👋 退出")
            break
        if not query or query.lower() == "q":
            print("👋 退出")
            break
        docs = pipeline.retrieve(query, k=args.k, collection_name=COLLECTION)
        show_results(query, docs)


if __name__ == "__main__":
    main()
