"""
做菜模式：菜谱 markdown 解析（原料清单 + 分步步骤）与步骤推送格式化

HowToCook 菜谱章节结构统一（375 个文件已验证）：
## 必备原料和工具 / ## 计算 / ## 操作（含 ### 小节 + 有序列表步骤）/ ## 附加内容
"""
import re


def parse_recipe_guide(content: str) -> tuple[str, list[dict]]:
    """从菜谱完整 markdown 解析做菜引导结构

    Returns:
        (原料清单原文, 步骤列表)；步骤项 {"section": 所属小节名, "text": 步骤内容}
    """
    ingredients = ""
    steps: list[dict] = []

    # 按 h2 标题切章节：split 结果为 [前言, '## 标题', 内容, '## 标题', 内容, ...]
    parts = re.split(r'^(## .+)$', content, flags=re.MULTILINE)
    for i in range(1, len(parts) - 1, 2):
        header, body = parts[i], parts[i + 1]
        if "原料" in header:
            ingredients = body.strip()
        elif header.strip() == "## 操作":
            steps = _parse_steps(body)

    return ingredients, steps


def _parse_steps(body: str) -> list[dict]:
    """解析「## 操作」章节：有序列表项各为一步，嵌套子项/续行并入当前步骤"""
    steps: list[dict] = []
    section = ""
    for line in body.splitlines():
        h3 = re.match(r'^###\s+(.+)', line)
        if h3:
            section = h3.group(1).strip()
            continue
        item = re.match(r'^\d+\.\s+(.*)', line)
        if item:
            steps.append({"section": section, "text": item.group(1).strip()})
        elif steps and line.strip():
            steps[-1]["text"] += "\n" + line.rstrip()
    return steps


def format_step(recipe: str, steps: list[dict], index: int) -> str:
    """格式化单步推送消息"""
    step = steps[index]
    prefix = f"（{step['section']}）" if step["section"] else ""
    lines = [f"**《{recipe}》第 {index + 1}/{len(steps)} 步**{prefix}", "", step["text"]]
    if index + 1 < len(steps):
        lines += ["", "---", "回复「下一步」继续，「上一步」返回，也可以随时问我问题。"]
    else:
        lines += ["", "---", "🎉 这是最后一步，做完就出锅啦！回复「退出」结束做菜模式。"]
    return "\n".join(lines)


def format_start(recipe: str, ingredients: str, steps: list[dict]) -> str:
    """做菜模式开场：原料清单 + 第 1 步"""
    parts = [f"好，我们开始做 **《{recipe}》**！共 {len(steps)} 步。"]
    if ingredients:
        parts += ["", "**先准备原料和工具**：", "", ingredients]
    parts += ["", "---", "", format_step(recipe, steps, 0)]
    return "\n".join(parts)
