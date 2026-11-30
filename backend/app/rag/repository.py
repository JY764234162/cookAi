"""
RAG 数据仓库：父块查询和操作
"""
from uuid import UUID
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.models import RecipeChunk, TipChunk


class RecipeChunkRepository:
    """菜品父块数据操作"""

    def __init__(self, session: AsyncSession):
        self.session = session

    def add(self, chunk: RecipeChunk) -> RecipeChunk:
        """添加单个菜品父块"""
        self.session.add(chunk)
        return chunk

    def add_all(self, chunks: list[RecipeChunk]) -> None:
        """批量添加菜品父块"""
        self.session.add_all(chunks)

    async def delete_by_recipe_id(self, recipe_id: str) -> None:
        """根据菜品ID删除父块"""
        stmt = delete(RecipeChunk).where(RecipeChunk.recipe_id == recipe_id)
        await self.session.execute(stmt)

    async def find_by_recipe_id(self, recipe_id: str) -> RecipeChunk:
        """根据菜品ID查询父块"""
        stmt = select(RecipeChunk).where(RecipeChunk.recipe_id == recipe_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def find_by_category(self, category: str) -> list[RecipeChunk]:
        """根据分类查询所有父块"""
        stmt = select(RecipeChunk).where(RecipeChunk.category == category)
        result = await self.session.execute(stmt)
        return result.scalars().all()


class TipChunkRepository:
    """技巧父块数据操作"""

    def __init__(self, session: AsyncSession):
        self.session = session

    def add(self, chunk: TipChunk) -> TipChunk:
        """添加单个技巧父块"""
        self.session.add(chunk)
        return chunk

    def add_all(self, chunks: list[TipChunk]) -> None:
        """批量添加技巧父块"""
        self.session.add_all(chunks)

    async def delete_by_tip_id(self, tip_id: str) -> None:
        """根据技巧ID删除父块"""
        stmt = delete(TipChunk).where(TipChunk.tip_id == tip_id)
        await self.session.execute(stmt)

    async def find_by_tip_id(self, tip_id: str) -> TipChunk:
        """根据技巧ID查询父块"""
        stmt = select(TipChunk).where(TipChunk.tip_id == tip_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def find_by_category(self, category: str) -> list[TipChunk]:
        """根据分类查询所有父块"""
        stmt = select(TipChunk).where(TipChunk.category == category)
        result = await self.session.execute(stmt)
        return result.scalars().all()
