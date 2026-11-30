"""
Markdown 文档加载器，用于解析菜品和技巧文档
"""
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
import re


@dataclass
class RecipeDocument:
    """菜品文档数据结构"""
    title: str                      # 菜名
    category: str                   # 分类（vegetable_dish, meat_dish等）
    content: str                    # 完整内容
    difficulty: Optional[str] = None      # 难度 (★★★)
    calories: Optional[str] = None        # 卡路里
    description: str = ""           # 简介
    ingredients: list[str] = None   # 食材列表
    steps: list[str] = None         # 烹饪步骤
    tips: list[str] = None          # 附加提示

    def __post_init__(self):
        if self.ingredients is None:
            self.ingredients = []
        if self.steps is None:
            self.steps = []
        if self.tips is None:
            self.tips = []


@dataclass
class TipDocument:
    """技巧文档数据结构"""
    title: str
    category: str
    content: str
    description: str = ""


class MarkdownRecipeLoader:
    """加载并解析 HowToCook 菜品 markdown"""

    @staticmethod
    def load_recipe(file_path: Path) -> Optional[RecipeDocument]:
        """解析单个菜品 markdown 文件"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 提取菜名（文件名）
            title = file_path.stem
            # 提取分类（父目录名）
            category = file_path.parent.name

            # 解析难度
            difficulty_match = re.search(r'预估烹饪难度：(.*?)(?:\n|$)', content)
            difficulty = difficulty_match.group(1) if difficulty_match else None

            # 解析卡路里
            calories_match = re.search(r'预估卡路里：(.*?)(?:\n|$)', content)
            calories = calories_match.group(1) if calories_match else None

            # 提取简介（标题后第一段）
            intro_match = re.search(r'# .*?\n\n(.*?)(?:\n##|\n预估)', content, re.DOTALL)
            description = intro_match.group(1).strip() if intro_match else ""

            # 提取食材
            ingredients = MarkdownRecipeLoader._extract_section(content, r'## 必备原料和工具')

            # 提取步骤
            steps = MarkdownRecipeLoader._extract_section(content, r'## 操作')

            # 提取附加提示
            tips = MarkdownRecipeLoader._extract_section(content, r'## 附加内容')

            return RecipeDocument(
                title=title,
                category=category,
                content=content,
                difficulty=difficulty,
                calories=calories,
                description=description,
                ingredients=ingredients,
                steps=steps,
                tips=tips
            )
        except Exception as e:
            print(f"Error loading recipe {file_path}: {e}")
            return None

    @staticmethod
    def _extract_section(content: str, section_pattern: str) -> list[str]:
        """从 markdown 内容中提取某个章节的项目列表"""
        section_match = re.search(f'{section_pattern}.*?(?=##|$)', content, re.DOTALL)
        if not section_match:
            return []

        section_content = section_match.group(0)
        # 提取所有 markdown list items
        items = re.findall(r'^- (.+)$', section_content, re.MULTILINE)

        return [item.strip() for item in items]

    @staticmethod
    def load_all_recipes(dishes_dir: Path) -> list[RecipeDocument]:
        """加载 dishes 目录下所有菜品"""
        recipes = []

        for md_file in dishes_dir.rglob('*.md'):
            # 跳过 template
            if 'template' in md_file.parts:
                continue

            recipe = MarkdownRecipeLoader.load_recipe(md_file)
            if recipe:
                recipes.append(recipe)

        return recipes


class MarkdownTipLoader:
    """加载并解析 HowToCook 技巧 markdown"""

    @staticmethod
    def load_tip(file_path: Path) -> Optional[TipDocument]:
        """解析单个技巧 markdown 文件"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            title = file_path.stem
            category = file_path.parent.name if file_path.parent.name != 'tips' else 'general'

            # 提取简介（标题后第一段）
            intro_match = re.search(r'# .*?\n\n(.*?)(?:\n##|$)', content, re.DOTALL)
            description = intro_match.group(1).strip() if intro_match else ""

            return TipDocument(
                title=title,
                category=category,
                content=content,
                description=description
            )
        except Exception as e:
            print(f"Error loading tip {file_path}: {e}")
            return None

    @staticmethod
    def load_all_tips(tips_dir: Path) -> list[TipDocument]:
        """加载 tips 目录下所有技巧"""
        tips = []

        for md_file in tips_dir.rglob('*.md'):
            tip = MarkdownTipLoader.load_tip(md_file)
            if tip:
                tips.append(tip)

        return tips
