"""
评测脚本：意图识别准确率 + RAG 检索命中率

用法（在 backend 目录下）：
  .venv/bin/python eval/run_eval.py                       # 全部评测
  .venv/bin/python eval/run_eval.py intent                # 只跑意图识别
  .venv/bin/python eval/run_eval.py retrieval             # 只跑检索
  .venv/bin/python eval/run_eval.py retrieval --no-rerank # 关掉 rerank 对比
  .venv/bin/python eval/run_eval.py retrieval --k 3       # 改 top-k

数据集：eval/datasets/*.jsonl（每行一个 case，字段见文件）
"""
import argparse
import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path

# 让脚本可以直接以文件路径方式运行（import app.*）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.messages import AIMessage, HumanMessage

DATA_DIR = Path(__file__).parent / "datasets"


def load_cases(filename: str) -> list[dict]:
    path = DATA_DIR / filename
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def to_messages(msgs: list[dict]):
    return [
        HumanMessage(content=m["content"]) if m["role"] == "user" else AIMessage(content=m["content"])
        for m in msgs
    ]


# ============ 意图识别评测 ============


def check_intent(case: dict, result, error: str | None) -> tuple[bool, str]:
    """校验单条意图 case，返回 (是否通过, 失败原因)"""
    if error:
        return False, f"调用失败: {error}"

    expect = case["expect"]
    exp_intents = expect["intent"]
    if isinstance(exp_intents, str):
        exp_intents = [exp_intents]

    actual = result.intent.value
    # 否定断言：expect.intent 中 "not_xxx" 表示意图不能为 xxx
    negative = [e[4:] for e in exp_intents if e.startswith("not_")]
    exp_intents = [e for e in exp_intents if not e.startswith("not_")]
    if actual in negative:
        return False, f"意图={actual}，不应为 {negative}"

    if "clarify" in exp_intents:
        # clarify 特殊：意图为 clarify 或 need_clarify=true 都算通过
        if actual != "clarify" and not result.need_clarify:
            return False, f"意图={actual} need_clarify={result.need_clarify}，期望反问"
    elif exp_intents and actual not in exp_intents:
        return False, f"意图={actual}，期望 {exp_intents}"

    if expect.get("dish_name"):
        if not result.dish_name or expect["dish_name"] not in result.dish_name:
            return False, f"dish_name={result.dish_name!r}，期望包含 {expect['dish_name']!r}"

    for ing in expect.get("ingredients", []):
        if not any(ing in got or got in ing for got in result.ingredients):
            return False, f"ingredients={result.ingredients}，缺少 {ing!r}"

    if expect.get("category"):
        if not result.category or expect["category"] not in result.category:
            return False, f"category={result.category!r}，期望 {expect['category']!r}"

    return True, ""


async def eval_intent() -> bool:
    from app.agents.intent_router import CookingIntentRouter

    router = CookingIntentRouter()
    cases = load_cases("intent_cases.jsonl")
    sem = asyncio.Semaphore(4)

    async def run(case):
        async with sem:
            try:
                result = await router.route(
                    to_messages(case["messages"]), cooking=case.get("cooking")
                )
                return case, result, None
            except Exception as e:
                return case, None, str(e)

    print(f"\n{'=' * 60}\n意图识别评测（{len(cases)} 条，模型: {router.route_model}）\n{'=' * 60}")
    results = await asyncio.gather(*(run(c) for c in cases))

    stats = defaultdict(lambda: [0, 0])  # category -> [通过, 总数]
    failures = []
    for case, result, error in results:
        cat = case["category"]
        stats[cat][1] += 1
        ok, reason = check_intent(case, result, error)
        if ok:
            stats[cat][0] += 1
        else:
            failures.append((case, result, reason))

    print(f"\n{'分类':<20} {'通过':>6} {'准确率':>8}")
    total_pass = total_all = 0
    for cat, (passed, total) in sorted(stats.items()):
        total_pass += passed
        total_all += total
        print(f"{cat:<20} {passed:>3}/{total:<3} {passed / total:>7.1%}")
    print(f"{'─' * 36}")
    print(f"{'总计':<20} {total_pass:>3}/{total_all:<3} {total_pass / total_all:>7.1%}")

    if failures:
        print(f"\n❌ 失败明细（{len(failures)} 条）:")
        for case, result, reason in failures:
            query = case["messages"][-1]["content"]
            print(f"  [{case['id']}] {query!r}")
            print(f"      原因: {reason}")
            if case.get("note"):
                print(f"      说明: {case['note']}")

    return total_pass == total_all


# ============ RAG 检索评测 ============


async def eval_retrieval(k: int, use_rerank: bool) -> bool:
    from app.rag import get_retriever

    retriever = await get_retriever()
    cases = load_cases("retrieval_cases.jsonl")
    sem = asyncio.Semaphore(2)  # rerank 走本地 Ollama，别开太多并发

    async def run(case):
        async with sem:
            docs = await retriever.retrieve_recipes(case["query"], k=k, use_rerank=use_rerank)
            titles = [d.metadata.get("recipe_title", "?") for d in docs]
            # 命中：任一期望词的子串出现在任一标题中，记录首个命中排名
            rank = next(
                (
                    i
                    for i, t in enumerate(titles, 1)
                    if any(exp in t for exp in case["expected_any"])
                ),
                None,
            )
            return case, titles, rank

    mode = "开" if use_rerank else "关"
    print(f"\n{'=' * 60}\nRAG 检索评测（{len(cases)} 条，top-{k}，rerank: {mode}）\n{'=' * 60}")
    results = await asyncio.gather(*(run(c) for c in cases))

    stats = defaultdict(lambda: [0, 0])  # category -> [命中, 总数]
    ranks = []
    failures = []
    for case, titles, rank in results:
        cat = case["category"]
        stats[cat][1] += 1
        if rank:
            stats[cat][0] += 1
            ranks.append(rank)
        else:
            failures.append((case, titles))

    print(f"\n{'分类':<20} {'命中':>6} {'命中率':>8}")
    total_hit = total_all = 0
    for cat, (hit, total) in sorted(stats.items()):
        total_hit += hit
        total_all += total
        print(f"{cat:<20} {hit:>3}/{total:<3} {hit / total:>7.1%}")
    print(f"{'─' * 36}")
    mrr = sum(1 / r for r in ranks) / total_all if total_all else 0
    avg_rank = sum(ranks) / len(ranks) if ranks else 0
    print(f"{'总计 (hit@' + str(k) + ')':<20} {total_hit:>3}/{total_all:<3} {total_hit / total_all:>7.1%}")
    print(f"命中平均排名: {avg_rank:.1f} | MRR: {mrr:.3f}")

    if failures:
        print(f"\n❌ 未命中明细（{len(failures)} 条）:")
        for case, titles in failures:
            print(f"  [{case['id']}] {case['query']!r} 期望: {case['expected_any']}")
            print(f"      实际召回: {titles}")
            if case.get("note"):
                print(f"      说明: {case['note']}")

    return total_hit == total_all


# ============ 入口 ============


async def main():
    parser = argparse.ArgumentParser(description="CookAI 评测：意图识别 + RAG 检索")
    parser.add_argument("target", nargs="?", default="all", choices=["all", "intent", "retrieval"])
    parser.add_argument("--k", type=int, default=5, help="检索 top-k（默认 5）")
    parser.add_argument("--no-rerank", action="store_true", help="关闭 rerank（对比用）")
    args = parser.parse_args()

    if args.target in ("all", "intent"):
        await eval_intent()
    if args.target in ("all", "retrieval"):
        await eval_retrieval(args.k, use_rerank=not args.no_rerank)


if __name__ == "__main__":
    asyncio.run(main())
