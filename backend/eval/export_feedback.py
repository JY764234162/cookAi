"""
导出用户点踩的反馈（bad case）为 jsonl，人工审核后改编进评测数据集

用法（在 backend 目录下）：
  .venv/bin/python eval/export_feedback.py            # 导出全部 👎 反馈
  .venv/bin/python eval/export_feedback.py --all      # 👍 也一起导出

输出：eval/datasets/feedback_bad_cases.jsonl（全量覆盖写）
人工审核后把有价值的 case 改编进 intent_cases.jsonl / retrieval_cases.jsonl。
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

# 让脚本可以直接以文件路径方式运行（import app.*）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.infra.database import AsyncSessionFactory, close_db
from app.modules.feedback.models import MessageFeedback

DATA_DIR = Path(__file__).parent / "datasets"


async def main(include_positive: bool) -> None:
    async with AsyncSessionFactory() as session:
        query = select(MessageFeedback).order_by(MessageFeedback.created_at.desc())
        if not include_positive:
            query = query.where(MessageFeedback.rating == -1)
        rows = list((await session.scalars(query)).all())

    out = DATA_DIR / "feedback_bad_cases.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({
                "rating": r.rating,
                "reason": r.reason,
                "user_content": r.user_content,
                "assistant_content": r.assistant_content,
                "session_id": r.session_id,
                "created_at": r.created_at.isoformat(),
            }, ensure_ascii=False) + "\n")

    print(f"✅ 导出 {len(rows)} 条反馈 → {out}")
    await close_db()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="导出用户反馈 bad case")
    parser.add_argument("--all", action="store_true", help="👍 反馈也一起导出")
    args = parser.parse_args()
    asyncio.run(main(args.all))
