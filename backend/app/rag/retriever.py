"""
RAG 检索器：混合召回（稠密 + 稀疏向量）+ 可配置 Rerank（Milvus 服务端 / Ollama 本地）
参考 hm-insurance 的实现
"""
import asyncio
import re
from typing import Optional

import httpx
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
    """创建 DashScope Rerank 函数（Milvus 服务端执行）"""
    return Function(
        name="dashscope_semantic_ranker",
        input_field_names=["text"],
        function_type=FunctionType.RERANK,
        params={
            "reranker": "model",
            "provider": "ali",
            "model_name": settings.rag.rerank_model,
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

    # ============ 核心检索（含可配置 Rerank） ============

    async def _hybrid_retrieve(
        self,
        query: str,
        k: int,
        fetch_k: int,
        use_rerank: bool,
    ) -> list[Document]:
        """混合检索统一入口，按 RERANK_PROVIDER 走不同重排路径"""
        provider = settings.rag.rerank_provider.lower()

        # milvus 模式：重排下推给 Milvus 服务端；ollama 模式：先取回候选再本地打分
        milvus_rerank = use_rerank and provider == "milvus"
        ollama_rerank = use_rerank and provider == "ollama"

        reranker = create_rerank_function(query) if milvus_rerank else None
        search_k = fetch_k if ollama_rerank else k

        docs = await self.vectorstore.asimilarity_search(
            query,
            k=search_k,
            fetch_k=fetch_k,
            reranker=reranker,
        )

        if ollama_rerank and docs:
            docs = await self._ollama_rerank(query, docs, k)

        return docs[:k]

    async def _ollama_rerank(
        self,
        query: str,
        docs: list[Document],
        k: int,
    ) -> list[Document]:
        """用本地 Ollama LLM 对候选文档打分重排（0-10 分，并发 4）"""
        semaphore = asyncio.Semaphore(4)

        async def score(client: httpx.AsyncClient, doc: Document) -> float:
            prompt = (
                "评估文档与查询的相关程度，只输出一个 0-10 的数字，不要输出其他内容。\n\n"
                f"查询：{query}\n\n文档：{doc.page_content[:500]}\n\n相关性得分："
            )
            async with semaphore:
                try:
                    resp = await client.post(
                        f"{settings.rag.ollama_base_url}/api/generate",
                        json={
                            "model": settings.rag.rerank_model,
                            "prompt": prompt,
                            "stream": False,
                            "options": {"temperature": 0, "num_predict": 8},
                        },
                        timeout=30,
                    )
                    text = resp.json().get("response", "")
                    match = re.search(r"\d+(?:\.\d+)?", text)
                    return float(match.group()) if match else 0.0
                except Exception as e:
                    logger.warning(f"Ollama rerank 打分失败: {e}")
                    return 0.0

        async with httpx.AsyncClient() as client:
            scores = await asyncio.gather(*(score(client, doc) for doc in docs))

        ranked = sorted(zip(docs, scores), key=lambda pair: pair[1], reverse=True)
        logger.info(f"✅ Ollama rerank 完成（{settings.rag.rerank_model}），top 分数: {[s for _, s in ranked[:k]]}")
        return [doc for doc, _ in ranked[:k]]

    # ============ 业务检索 ============

    async def retrieve_recipes(
        self,
        query: str,
        k: int = 5,
        fetch_k: int = 20,
        use_rerank: bool = True
    ) -> list[Document]:
        """混合检索菜品（稠密 + 稀疏）+ Rerank"""
        try:
            docs = await self._hybrid_retrieve(query, k, fetch_k, use_rerank)
            # 过滤只返回菜品
            return [d for d in docs if d.metadata.get("source") == "recipe"][:k]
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
            docs = await self._hybrid_retrieve(query, k, fetch_k, use_rerank)
            return [d for d in docs if d.metadata.get("source") == "tip"][:k]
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
        """按分类检索（混合召回）"""
        try:
            docs = await self._hybrid_retrieve(category, k, fetch_k, use_rerank)
            return [d for d in docs if d.metadata.get("category") == category][:k]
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
        """根据食材搜索菜品（混合召回）"""
        try:
            query = " ".join(ingredients)
            docs = await self._hybrid_retrieve(query, k, fetch_k, use_rerank)
            return [d for d in docs if d.metadata.get("source") == "recipe"][:k]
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
        """混合检索（稠密 + 稀疏 + Rerank）并返回统计信息"""
        try:
            docs = await self._hybrid_retrieve(query, k, fetch_k, use_rerank)

            stats = {
                "total_retrieved": len(docs),
                "recipes": len([d for d in docs if d.metadata.get("source") == "recipe"]),
                "tips": len([d for d in docs if d.metadata.get("source") == "tip"]),
                "rerank_provider": settings.rag.rerank_provider if use_rerank else "off",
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
