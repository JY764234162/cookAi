"""
烹饪主 Agent 编排器：意图识别 → 确定性分支路由
"""
from langgraph.constants import START, END
from langgraph.graph import StateGraph

from app.agents import nodes
from app.agents.intent_router import router
from app.agents.schemas import AgentState, Intent
from app.core.logging import get_logger

logger = get_logger(__name__)

# 意图 → 节点名 映射
INTENT_NODE_MAP = {
    Intent.RECIPE_SEARCH: "rag_qa",
    Intent.STEP_QA: "rag_qa",
    Intent.NUTRITION_QA: "rag_qa",
    Intent.INGREDIENT_SEARCH: "ingredient_search",
    Intent.RECIPE_RECOMMEND: "recommend",
    Intent.COOK_START: "cook_start",
    Intent.COOK_CONTROL: "cook_control",
    Intent.REMEMBER: "remember",
    Intent.CLARIFY: "clarify",
    Intent.CHITCHAT: "chitchat",
    Intent.FALLBACK: "fallback",
}


async def intent_node(state: AgentState) -> dict:
    """意图识别节点：分类 + 槽位 + 指代消解 + 澄清判断"""
    result = await router.route(state["messages"], cooking=state.get("cooking"))

    intent = result.intent

    # 澄清降级：已澄清过 1 次仍模糊，或模型给了反问但意图本身明确 → 直接放行去检索
    if intent == Intent.CLARIFY or result.need_clarify:
        if state.get("clarify_count", 0) >= 1:
            intent = Intent.RECIPE_SEARCH
            logger.info("已澄清过，降级为 recipe_search 直接检索")
        else:
            intent = Intent.CLARIFY

    return {
        "intent": intent,
        "resolved_query": result.resolved_query,
        "slots": {
            "dish_name": result.dish_name,
            "ingredients": result.ingredients,
            "category": result.category,
            "clarify_question": result.clarify_question,
        },
    }


def route_by_intent(state: AgentState) -> str:
    """按意图路由到对应分支节点"""
    return INTENT_NODE_MAP.get(state.get("intent", Intent.FALLBACK), "fallback")


def build_orchestrator(checkpointer=None):
    """构建并编译主 StateGraph

    Args:
        checkpointer: LangGraph checkpointer（如 AsyncPostgresSaver），
                      传入后会话状态按 thread_id 持久化；None 为无状态
    """
    graph = StateGraph(AgentState)

    # 节点
    graph.add_node("intent", intent_node)
    graph.add_node("rag_qa", nodes.rag_qa_node)
    graph.add_node("ingredient_search", nodes.ingredient_search_node)
    graph.add_node("recommend", nodes.recommend_node)
    graph.add_node("cook_start", nodes.cook_start_node)
    graph.add_node("cook_control", nodes.cook_control_node)
    graph.add_node("remember", nodes.remember_node)
    graph.add_node("clarify", nodes.clarify_node)
    graph.add_node("chitchat", nodes.chitchat_node)
    graph.add_node("fallback", nodes.fallback_node)

    # 边：START → intent → 按意图分发 → END
    graph.add_edge(START, "intent")
    graph.add_conditional_edges("intent", route_by_intent)
    for node_name in set(INTENT_NODE_MAP.values()):
        graph.add_edge(node_name, END)

    compiled = graph.compile(checkpointer=checkpointer)
    logger.info("🔧 主 Agent 编排器初始化完毕 ✅")
    return compiled
