"""
Agent 状态定义和意图枚举
"""
from enum import Enum
from dataclasses import dataclass, field
from langchain_core.messages import BaseMessage


class Intent(str, Enum):
    """用户意图枚举"""
    RECIPE_SEARCH = "recipe_search"           # 查菜谱
    RECIPE_DETAIL = "recipe_detail"           # 获取菜谱详情
    INGREDIENT_SUBSTITUTE = "ingredient_substitute"  # 食材替代
    COOKING_TIPS = "cooking_tips"             # 做菜技巧
    QUICK_RECIPE = "quick_recipe"             # 快手菜
    TIME_ESTIMATE = "time_estimate"           # 时间预估
    DIFFICULTY_FILTER = "difficulty_filter"   # 难度筛选
    CHITCHAT = "chitchat"                     # 闲聊
    FALLBACK = "fallback"                     # 兜底


@dataclass
class CookingAgentState:
    """烹饪 Agent 状态"""
    messages: list[BaseMessage] = field(default_factory=list)
    active_workflow: str = ""                  # 当前活跃工作流
    previous_workflow: str = ""                # 上一个工作流
    current_intent: Intent = Intent.FALLBACK   # 当前识别意图
    context: dict = field(default_factory=dict)  # 上下文信息
    history: dict = field(default_factory=dict)  # 会话历史
