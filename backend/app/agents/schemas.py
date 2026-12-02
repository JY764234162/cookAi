"""
Agent 状态定义、意图枚举、结构化输出 Schema
"""
from enum import Enum
from typing import Annotated, Optional

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from typing_extensions import TypedDict


class Intent(str, Enum):
    """用户意图枚举"""
    RECIPE_SEARCH = "recipe_search"          # 查菜谱、怎么做某道菜
    STEP_QA = "step_qa"                      # 某道菜的步骤/细节追问
    NUTRITION_QA = "nutrition_qa"            # 热量/营养属性
    INGREDIENT_SEARCH = "ingredient_search"  # 有食材能做什么
    RECIPE_RECOMMEND = "recipe_recommend"    # 推荐菜品
    COOK_START = "cook_start"                # 开始做菜（进入分步引导模式）
    COOK_CONTROL = "cook_control"            # 做菜模式控制（下一步/上一步/退出）
    REMEMBER = "remember"                    # 主动要求记住偏好（触发人工确认中断）
    CLARIFY = "clarify"                      # 查询过模糊，需反问
    CHITCHAT = "chitchat"                    # 闲聊寒暄
    FALLBACK = "fallback"                    # 无法识别


class IntentResult(BaseModel):
    """意图识别结构化输出"""
    intent: Intent = Field(description="用户意图")
    dish_name: Optional[str] = Field(default=None, description="涉及的菜品名称，如「红烧肉」")
    ingredients: list[str] = Field(default_factory=list, description="用户提到的食材列表")
    category: Optional[str] = Field(default=None, description="菜品分类，如 素菜/肉菜/汤/早餐/甜品")
    resolved_query: str = Field(description="结合对话历史补全后的完整查询（指代消解），无历史时等于用户原话")
    need_clarify: bool = Field(default=False, description="信息是否严重不足、必须反问用户才能继续")
    clarify_question: Optional[str] = Field(default=None, description="need_clarify 为 true 时要反问用户的问题")


class AgentState(TypedDict, total=False):
    """LangGraph 主状态"""
    messages: Annotated[list[BaseMessage], add_messages]
    user_id: str                   # 当前用户（用于记忆注入）
    intent: Intent                 # 本轮识别出的意图
    resolved_query: str            # 指代消解后的查询
    slots: dict                    # dish_name / ingredients / category
    clarify_count: int             # 本会话已澄清次数（最多 1 次）
    cooking: Optional[dict]        # 做菜模式状态 {"recipe": 菜名, "steps": [...], "index": 当前步}
