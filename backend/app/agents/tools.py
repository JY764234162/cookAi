"""
烹饪 Agent 工具定义
"""
from langchain.tools import tool
from app.rag import get_retriever


@tool
async def search_recipes(query: str, k: int = 5):
    """
    搜索菜谱。当用户想要查找某道菜或按关键词搜索时使用。

    Args:
        query: 搜索关键词，如"红烧肉"、"素菜"、"快手菜"
        k: 返回结果数量，默认5

    Returns:
        相关菜谱列表，包含菜名、难度、耗时等信息
    """
    retriever = await get_retriever()
    docs = await retriever.retrieve_recipes(query, k=k)

    if not docs:
        return f"抱歉，没有找到关于'{query}'的菜谱。"

    results = []
    for doc in docs:
        result = {
            "title": doc.metadata.get("title"),
            "category": doc.metadata.get("category"),
            "difficulty": doc.metadata.get("difficulty"),
            "calories": doc.metadata.get("calories"),
            "excerpt": doc.page_content[:200]
        }
        results.append(result)

    return results


@tool
async def get_recipe_details(recipe_title: str):
    """
    获取菜谱完整详情。当用户需要菜谱的完整步骤、材料时使用。

    Args:
        recipe_title: 菜品名称，如"宫保鸡丁"

    Returns:
        菜谱完整内容
    """
    retriever = await get_retriever()
    content = await retriever.get_recipe_full_content(recipe_title)

    if not content:
        return f"抱歉，没有找到'{recipe_title}'的完整菜谱。"

    return content


@tool
async def search_cooking_tips(query: str, k: int = 3):
    """
    搜索做菜技巧。当用户想要了解烹饪技巧、小窍门时使用。

    Args:
        query: 技巧关键词，如"油温判断"、"切菜技巧"、"火候"
        k: 返回结果数量，默认3

    Returns:
        相关技巧文档
    """
    retriever = await get_retriever()
    docs = await retriever.retrieve_tips(query, k=k)

    if not docs:
        return f"抱歉，没有找到关于'{query}'的技巧。"

    results = []
    for doc in docs:
        result = {
            "title": doc.metadata.get("title"),
            "category": doc.metadata.get("category"),
            "content": doc.page_content[:300]
        }
        results.append(result)

    return results


@tool
async def search_by_ingredients(ingredients: list[str], k: int = 10):
    """
    根据食材搜索菜谱。当用户说"我有XX、YY，能做什么菜"时使用。

    Args:
        ingredients: 食材列表，如 ["番茄", "鸡蛋"]
        k: 返回结果数量

    Returns:
        包含这些食材的菜谱列表
    """
    retriever = await get_retriever()
    docs = await retriever.search_by_ingredients(ingredients, k=k)

    if not docs:
        ingredients_str = "、".join(ingredients)
        return f"抱歉，没有找到包含 {ingredients_str} 的菜谱。"

    results = []
    for doc in docs:
        result = {
            "title": doc.metadata.get("title"),
            "difficulty": doc.metadata.get("difficulty"),
            "excerpt": doc.page_content[:150]
        }
        results.append(result)

    return results


@tool
async def search_by_category(category: str, k: int = 10):
    """
    按菜品分类搜索。如"肉菜"、"素菜"、"汤"等。

    Args:
        category: 分类名称，如 vegetable_dish, meat_dish, soup, dessert
        k: 返回结果数量

    Returns:
        该分类下的菜谱列表
    """
    retriever = await get_retriever()
    docs = await retriever.search_by_category(category, k=k)

    if not docs:
        return f"抱歉，没有找到'{category}'分类下的菜谱。"

    results = []
    for doc in docs:
        result = {
            "title": doc.metadata.get("title"),
            "difficulty": doc.metadata.get("difficulty"),
            "excerpt": doc.page_content[:150]
        }
        results.append(result)

    return results


# 导出所有工具
COOKING_TOOLS = [
    search_recipes,
    get_recipe_details,
    search_cooking_tips,
    search_by_ingredients,
    search_by_category
]
