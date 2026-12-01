"""
CookAI 主 Agent 多轮对话 Demo

使用方法：
    python scripts/chat_demo.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.messages import AIMessage, HumanMessage

from app.agents import build_orchestrator

BANNER = """🍳 CookAI 对话 Demo（输入 q 退出）
试试这些：
  - 红烧肉怎么做
  - 那需要多少油？（追问，测试指代消解）
  - 我有鸡蛋和西红柿能做什么
  - 推荐几个素菜
  - 红烧肉多少卡
  - 你好
"""


async def main():
    agent = build_orchestrator()
    print(BANNER)

    # 持续累积的会话状态（messages + clarify_count 跨轮保持）
    state = {"messages": [], "clarify_count": 0}

    while True:
        try:
            user_input = input("你> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n👋 再见！")
            break

        if not user_input or user_input.lower() == "q":
            print("👋 再见！")
            break

        state["messages"].append(HumanMessage(content=user_input))
        state = await agent.ainvoke(state)

        ai_message: AIMessage = state["messages"][-1]
        print(f"\nCookAI [{state.get('intent', '?')}]> {ai_message.content}\n")


if __name__ == "__main__":
    asyncio.run(main())
