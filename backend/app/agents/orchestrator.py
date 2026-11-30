"""
烹饪工作流编排器 - 主 StateGraph
"""
from langchain_core.messages import AIMessage, BaseMessage
from langgraph.constants import START, END
from langgraph.graph import StateGraph
from langgraph.types import Command

from app.agents.schemas import CookingAgentState, Intent
from app.agents.intent_router import router
from app.agents.cooking_advisor import get_cooking_advisor
from app.core.logging import get_logger

logger = get_logger(__name__)


def route_node(state: CookingAgentState) -> Command[Intent]:
    """
    意图识别节点：判断用户意图，路由到相应工作流
    """
    # 获取用户最新消息
    messages = state.messages
    if not messages:
        return Command(
            update={
                "active_workflow": "fallback",
                "current_intent": Intent.FALLBACK
            },
            goto=END
        )

    # 获取用户消息文本
    user_message = messages[-1].content if hasattr(messages[-1], 'content') else str(messages[-1])

    # 获取上下文
    previous_workflow = state.previous_workflow or ""
    previous_ai = _find_previous_ai_message(messages)
    context = f"上一工作流: {previous_workflow}\n上一回复: {previous_ai}"

    # 路由识别
    result = router.route(user_message, context)

    if isinstance(result, str):
        # 识别为寒暄，直接返回固定回复
        logger.info(f"寒暄回复: {result[:50]}")
        return Command(
            update={
                "active_workflow": "chitchat",
                "current_intent": Intent.CHITCHAT,
                "previous_workflow": previous_workflow,
                "messages": state.messages + [AIMessage(content=result)]
            },
            goto=END
        )

    # 识别为业务意图，路由到 cooking_advisor
    intent = result
    logger.info(f"业务意图: {intent.value}")

    return Command(
        update={
            "active_workflow": "cooking_advisor",
            "current_intent": intent,
            "previous_workflow": previous_workflow
        },
        goto="cooking_advisor"
    )


async def cooking_advisor_node(state: CookingAgentState) -> Command:
    """
    烹饪 Agent 节点：处理业务意图
    """
    try:
        # 获取 Agent
        advisor = await get_cooking_advisor()

        # 执行 Agent
        messages = state.messages
        config = {"configurable": {"thread_id": "default"}}

        # 调用 Agent（流式处理）
        result = advisor.invoke(
            {"messages": messages},
            config=config
        )

        # 提取 AI 回复
        ai_message = result["messages"][-1]

        logger.info(f"Agent 回复成功")

        return Command(
            update={
                "messages": state.messages + [ai_message],
                "active_workflow": "done"
            },
            goto=END
        )

    except Exception as e:
        logger.error(f"Agent 执行失败: {e}")
        error_msg = f"抱歉，我处理时出了问题: {str(e)}"

        return Command(
            update={
                "messages": state.messages + [AIMessage(content=error_msg)],
                "active_workflow": "error"
            },
            goto=END
        )


def _find_previous_ai_message(messages: list[BaseMessage]) -> str:
    """查找上一条 AI 消息"""
    for message in reversed(messages[:-1]):
        if isinstance(message, AIMessage):
            content = message.content
            if isinstance(content, str):
                return content[:100]

    return ""


async def init_cooking_orchestrator() -> StateGraph:
    """初始化主编排工作流"""
    # 创建 StateGraph
    graph = StateGraph(CookingAgentState)

    # 添加节点
    graph.add_node("route", route_node)
    graph.add_node("cooking_advisor", cooking_advisor_node)

    # 添加边
    graph.add_edge(START, "route")
    graph.add_edge("cooking_advisor", END)

    # 编译
    compiled_graph = graph.compile()
    logger.info("🔧 主编排工作流初始化完毕 ✅")

    return compiled_graph
