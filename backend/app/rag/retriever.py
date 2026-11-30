"""
RAG 检索器：供 Agent 调用的检索工具（子块 + 父块）
"""
from typing import Optional
from langchain_milvus import Milvus
from langchain_core.documents import Document

from app.core.config import settings
from app.core.logging import get_logger
from app.rag.pipeline import get_embeddings
from app.rag.repository import RecipeChunkRepository, TipChunkRepository
from app.infra.database import AsyncSessionFactory

logger = get_logger(__name__)


class CookingRetriever:
    """烹饪 RAG 检索器（子块向量检索 + 父块完整内容）"""

    def __init__(self, collection_name: str = None):
        collection_name = collection_name or settings.rag.collection_name
        self.embeddings = get_embeddings()
        self.collection_name = collection_name
        self.vectorstore = Milvus(
            embedding_function=self.embeddings,
            collection_name=collection_name,
            connection_args={"uri": settings.rag.milvus_url}
        )

    async def retrieve_recipes(
        self,
        query: str,
        k: int = 5,
        source_filter: str = "recipe"
    ) -> list[Document]:
        """
        检索相关菜品

        Args:
            query: 查询词（如"红烧肉"、"快手菜"、"素菜"）
            k: 返回结果数量
            source_filter: 过滤来源（recipe/tip）

        Returns:
            相关菜品文档列表
        """
        try:
            docs = self.vectorstore.similarity_search(query, k=k)

            # 按来源过滤
            filtered_docs = [
                doc for doc in docs
                if doc.metadata.get("source") == source_filter
            ]

            return filtered_docs[:k]

        except Exception as e:
            logger.error(f"❌ 检索失败: {e}")
            return []

    async def retrieve_tips(
        self,
        query: str,
        k: int = 3
    ) -> list[Document]:
        """检索相关技巧"""
        return await self.retrieve_recipes(query, k, source_filter="tip")

    async def search_by_category(
        self,
        category: str,
        k: int = 10
    ) -> list[Document]:
        """
        按分类检索（如 meat_dish, vegetable_dish 等）

        Args:
            category: 分类名称
            k: 返回结果数量

        Returns:
            该分类下的文档
        """
        try:
            # 由于 Milvus LangChain 没有直接支持元数据过滤，
            # 这里先通过相关性搜索，然后在客户端过滤
            docs = self.vectorstore.similarity_search(category, k=k*2)

            filtered_docs = [
                doc for doc in docs
                if doc.metadata.get("category") == category
            ]

            return filtered_docs[:k]

        except Exception as e:
            logger.error(f"❌ 分类检索失败: {e}")
            return []

    async def search_by_ingredients(
        self,
        ingredients: list[str],
        k: int = 10
    ) -> list[Document]:
        """
        根据食材搜索菜品

        Args:
            ingredients: 食材列表（如 ["番茄", "鸡蛋"]）
            k: 返回结果数量

        Returns:
            包含这些食材的菜品
        """
        try:
            query = " ".join(ingredients)
            docs = self.vectorstore.similarity_search(query, k=k)

            # 过滤只返回菜品，不返回技巧
            recipe_docs = [
                doc for doc in docs
                if doc.metadata.get("source") == "recipe"
            ]

            return recipe_docs[:k]

        except Exception as e:
            logger.error(f"❌ 食材搜索失败: {e}")
            return []

    async def get_recipe_full_content(
        self,
        recipe_title: str
    ) -> Optional[str]:
        """获取某个菜品的完整内容（从 PostgreSQL 父块）"""
        try:
            async with AsyncSessionFactory() as session:
                from app.rag.repository import RecipeChunkRepository
                repository = RecipeChunkRepository(session)
                parent = await repository.find_by_recipe_id(recipe_title)
                return parent.content if parent else None

        except Exception as e:
            logger.error(f"❌ 获取完整内容失败: {e}")
            return None

    async def get_tip_full_content(
        self,
        tip_title: str
    ) -> Optional[str]:
        """获取某个技巧的完整内容（从 PostgreSQL 父块）"""
        try:
            async with AsyncSessionFactory() as session:
                from app.rag.repository import TipChunkRepository
                repository = TipChunkRepository(session)
                parent = await repository.find_by_tip_id(tip_title)
                return parent.content if parent else None

        except Exception as e:
            logger.error(f"❌ 获取完整内容失败: {e}")
            return None


# 全局检索器实例（延迟初始化）
_retriever: Optional[CookingRetriever] = None


async def get_retriever() -> CookingRetriever:
    """获取全局检索器实例"""
    global _retriever

    if _retriever is None:
        _retriever = CookingRetriever()

    return _retriever

