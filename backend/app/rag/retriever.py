"""
RAG 检索器：混合召回（稠密 + 稀疏向量）+ Rerank
参考 hm-insurance 的实现
"""
from typing import Optional
from langchain_milvus import Milvus, BM25BuiltInFunction
from langchain_core.documents import Document
from pymilvus import Function, FunctionType

from app.core.config import settings
from app.core.logging import get_logger
from app.rag.pipeline import get_embeddings
from app.rag.repository import RecipeChunkRepository, TipChunkRepository
from app.infra.database import AsyncSessionFactory

logger = get_logger(__name__)


def create_rerank_function(query: str) -> Function:
    """创建 DashScope Rerank 函数"""
    return Function(
        name="dashscope_semantic_ranker",
        input_field_names=["text"],
        function_type=FunctionType.RERANK,
        params={
            "reranker": "model",
            "provider": "ali",
            "model_name": "qwen3.7-text-rerank",
            "queries": [query],
            "max_client_batch_size": 10,
        },
    )


class CookingRetriever:
    """烹饪 RAG 检索器（混合召回 + Rerank + 父块查询）"""

    def __init__(self, collection_name: str = None):
        collection_name = collection_name or settings.rag.collection_name
        self.embeddings = get_embeddings()
        self.collection_name = collection_name

        # 配置混合检索：稠密向量（embedding）+ 稀疏向量（BM25）
        self.vectorstore = Milvus(
            embedding_function=self.embeddings,
            collection_name=collection_name,
            builtin_function=BM25BuiltInFunction(
                analyzer_params={"type": "chinese"}
            ),
            vector_field=["dense", "sparse"],
            connection_args={"uri": settings.rag.milvus_url},
            auto_id=True,
        )

    async def retrieve_recipes(
        self,
        query: str,
        k: int = 5,
        fetch_k: int = 20,
        use_rerank: bool = True
    ) -> list[Document]:
        """
        混合检索菜品（稠密 + 稀疏）+ Rerank

        Args:
            query: 查询词
            k: 返回结果数量
            fetch_k: 初筛返回的文档数量
            use_rerank: 是否使用 Rerank 重排序

        Returns:
            排序后的相关菜品文档
        """
        try:
            # 混合检索 + rerank
            reranker = create_rerank_function(query) if use_rerank else None

            docs = await self.vectorstore.asimilarity_search(
                query,
                k=k,
                fetch_k=fetch_k,
                reranker=reranker
            )

            # 过滤只返回菜品
            recipe_docs = [
                doc for doc in docs
                if doc.metadata.get("source") == "recipe"
            ]

            return recipe_docs[:k]

        except Exception as e:
            logger.error(f"❌ 菜品检索失败: {e}")
            return []

    async def retrieve_tips(
        self,
        query: str,
        k: int = 3,
        fetch_k: int = 15,
        use_rerank: bool = True
    ) -> list[Document]:
        """混合检索技巧"""
        try:
            reranker = create_rerank_function(query) if use_rerank else None

            docs = await self.vectorstore.asimilarity_search(
                query,
                k=k,
                fetch_k=fetch_k,
                reranker=reranker
            )

            # 过滤只返回技巧
            tip_docs = [
                doc for doc in docs
                if doc.metadata.get("source") == "tip"
            ]

            return tip_docs[:k]

        except Exception as e:
            logger.error(f"❌ 技巧检索失败: {e}")
            return []

    async def search_by_category(
        self,
        category: str,
        k: int = 10,
        fetch_k: int = 30,
        use_rerank: bool = True
    ) -> list[Document]:
        """
        按分类检索（混合召回）

        Args:
            category: 分类名称
            k: 返回结果数量
            fetch_k: 初筛返回的文档数量
            use_rerank: 是否使用 Rerank

        Returns:
            该分类下的文档
        """
        try:
            reranker = create_rerank_function(category) if use_rerank else None

            docs = await self.vectorstore.asimilarity_search(
                category,
                k=k,
                fetch_k=fetch_k,
                reranker=reranker
            )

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
        k: int = 10,
        fetch_k: int = 30,
        use_rerank: bool = True
    ) -> list[Document]:
        """
        根据食材搜索菜品（混合召回）

        Args:
            ingredients: 食材列表
            k: 返回结果数量
            fetch_k: 初筛返回的文档数量
            use_rerank: 是否使用 Rerank

        Returns:
            包含这些食材的菜品
        """
        try:
            query = " ".join(ingredients)
            reranker = create_rerank_function(query) if use_rerank else None

            docs = await self.vectorstore.asimilarity_search(
                query,
                k=k,
                fetch_k=fetch_k,
                reranker=reranker
            )

            # 过滤只返回菜品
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
                repository = RecipeChunkRepository(session)
                parent = await repository.find_by_recipe_id(recipe_title)
                return parent.content if parent else None

        except Exception as e:
            logger.error(f"❌ 获取菜品完整内容失败: {e}")
            return None

    async def get_tip_full_content(
        self,
        tip_title: str
    ) -> Optional[str]:
        """获取某个技巧的完整内容（从 PostgreSQL 父块）"""
        try:
            async with AsyncSessionFactory() as session:
                repository = TipChunkRepository(session)
                parent = await repository.find_by_tip_id(tip_title)
                return parent.content if parent else None

        except Exception as e:
            logger.error(f"❌ 获取技巧完整内容失败: {e}")
            return None

    async def hybrid_search(
        self,
        query: str,
        k: int = 5,
        fetch_k: int = 20,
        use_rerank: bool = True
    ) -> tuple[list[Document], dict]:
        """
        混合检索（稠密 + 稀疏 + Rerank）并返回统计信息

        Args:
            query: 查询词
            k: 返回结果数量
            fetch_k: 初筛返回的文档数量
            use_rerank: 是否使用 Rerank

        Returns:
            (检索结果, 统计信息)
        """
        try:
            reranker = create_rerank_function(query) if use_rerank else None

            docs = await self.vectorstore.asimilarity_search(
                query,
                k=k,
                fetch_k=fetch_k,
                reranker=reranker
            )

            stats = {
                "total_retrieved": len(docs),
                "recipes": len([d for d in docs if d.metadata.get("source") == "recipe"]),
                "tips": len([d for d in docs if d.metadata.get("source") == "tip"]),
                "rerank_used": use_rerank,
            }

            logger.info(f"✅ 混合检索完成: {stats}")
            return docs, stats

        except Exception as e:
            logger.error(f"❌ 混合检索失败: {e}")
            return [], {"error": str(e)}


# 全局检索器实例（延迟初始化）
_retriever: Optional[CookingRetriever] = None


async def get_retriever() -> CookingRetriever:
    """获取全局检索器实例"""
    global _retriever

    if _retriever is None:
        _retriever = CookingRetriever()

    return _retriever
