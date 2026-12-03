"""
RAG 检索器：混合召回（稠密 + 稀疏向量）+ 可配置 Rerank（Milvus 服务端 / Ollama 本地）
参考 hm-insurance 的实现
"""
import asyncio
from typing import Optional

import httpx
from langchain_milvus import Milvus, BM25BuiltInFunction
from langchain_core.documents import Document
from pymilvus import Function, FunctionType

from app.core.config import settings
from app.core.logging import get_logger, get_rag_logger
from app.rag.pipeline import get_embeddings
from app.rag.repository import RecipeChunkRepository
from app.infra.database import AsyncSessionFactory

logger = get_logger(__name__)
rag_log = get_rag_logger()


def _doc_brief(doc: Document) -> str:
    """文档单行摘要：标题 | 内容预览（前 80 字，换行压平）"""
    title = doc.metadata.get("recipe_title") or doc.metadata.get("source") or "?"
    preview = " ".join(doc.page_content.split())[:80]
    return f"{title} | {preview}"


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

        # milvus 模式：重排下推给 Milvus 服务端；ollama 模式：先取回候选再本地重排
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

        rag_log.info("=" * 70)
        rag_log.info(
            f"[输入] query={query!r} | k={k} fetch_k={fetch_k} "
            f"rerank={provider if use_rerank else 'off'}"
        )
        rag_log.info(f"[召回] 混合检索候选 {len(docs)} 条（rerank 前）:")
        for i, d in enumerate(docs, 1):
            rag_log.info(f"  {i:>2}. {_doc_brief(d)}")

        if ollama_rerank and docs:
            docs = await self._ollama_rerank(query, docs, k)

        result = docs[:k]
        rag_log.info(f"[输出] 最终返回 {len(result)} 条:")
        for i, d in enumerate(result, 1):
            rag_log.info(f"  {i:>2}. {_doc_brief(d)}")

        return result

    async def _ollama_rerank(
        self,
        query: str,
        docs: list[Document],
        k: int,
    ) -> list[Document]:
        """Qwen3-Reranker 重排：取 yes token 的概率作为相关性分数（并发 4）

        通过 Ollama OpenAI 兼容端点请求 logprobs；若端点不支持 logprobs，
        退化为 yes/no 硬标签（同分时保持混合检索原顺序）。
        """
        import math

        semaphore = asyncio.Semaphore(4)
        base_url = settings.rag.ollama_base_url

        async def score(client: httpx.AsyncClient, doc: Document) -> float:
            async with semaphore:
                try:
                    resp = await client.post(
                        f"{base_url}/v1/chat/completions",
                        json={
                            "model": settings.rag.rerank_model,
                            "messages": [
                                {
                                    "role": "system",
                                    "content": 'Judge whether the Document meets the requirements based on the Query and the Instruct provided. Note that the answer can only be "yes" or "no".',
                                },
                                {
                                    "role": "user",
                                    "content": (
                                        "<Instruct>: 给定一个烹饪问题，判断文档是否能回答该问题\n"
                                        f"<Query>: {query}\n"
                                        f"<Document>: {doc.page_content[:500]}"
                                    ),
                                },
                            ],
                            "max_tokens": 1,
                            "temperature": 0,
                            "logprobs": True,
                            "top_logprobs": 20,
                        },
                        timeout=30,
                    )
                    choice = resp.json()["choices"][0]

                    # 优先：从 top_logprobs 取 yes 的概率（连续分数，区分度好）
                    try:
                        top_logprobs = choice["logprobs"]["content"][0]["top_logprobs"]
                        for token_info in top_logprobs:
                            if token_info["token"].strip().lower() == "yes":
                                return math.exp(token_info["logprob"])
                    except (KeyError, IndexError, TypeError):
                        pass

                    # 退化：硬标签（yes=1 / no=0，同分保持原检索顺序）
                    text = (choice.get("message", {}).get("content") or "").strip().lower()
                    return 1.0 if "yes" in text else 0.0

                except Exception as e:
                    logger.warning(f"Ollama rerank 打分失败: {e}")
                    return 0.0

        async with httpx.AsyncClient() as client:
            scores = await asyncio.gather(*(score(client, doc) for doc in docs))

        # sorted 稳定排序：同分时保持混合检索的原始相关性顺序
        ranked = sorted(zip(docs, scores), key=lambda pair: pair[1], reverse=True)
        logger.info(
            f"✅ Qwen3-Reranker 重排完成（{settings.rag.rerank_model}），"
            f"top 分数: {[round(s, 3) for _, s in ranked[:k]]}"
        )
        rag_log.info(f"[Rerank] Qwen3-Reranker 打分明细（{settings.rag.rerank_model}）:")
        for doc, s in ranked:
            rag_log.info(f"  {s:.4f} | {_doc_brief(doc)}")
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
            filtered = [d for d in docs if d.metadata.get("source") == "recipe"][:k]
            if len(filtered) < min(len(docs), k):
                rag_log.info(f"[过滤] source=recipe 过滤后剩 {len(filtered)} 条（原 {len(docs)} 条）")
            return filtered
        except Exception as e:
            logger.error(f"❌ 菜品检索失败: {e}")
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

    async def find_recipe(self, dish_name: str) -> Optional[tuple[str, str]]:
        """按菜名查找菜谱（精确 → 标题模糊匹配），返回 (标题, 完整内容)；找不到返回 None

        多候选时用向量检索选最相关的一个。不做无门槛的向量兜底——
        避免"佛跳墙"（库中没有）被匹配到不相干的菜。
        """
        try:
            async with AsyncSessionFactory() as session:
                repository = RecipeChunkRepository(session)

                # 1. 精确匹配
                parent = await repository.find_by_recipe_id(dish_name)
                if parent:
                    return parent.recipe_id, parent.content

                # 2. 标题模糊匹配（"红烧肉" → 简易红烧肉/湖南家常红烧肉/...）
                candidates = await repository.find_titles_like(dish_name)
                if not candidates:
                    return None
                if len(candidates) == 1:
                    title = candidates[0]
                else:
                    # 多候选：向量检索选语义最相关的（必须在候选集内）
                    docs = await self.retrieve_recipes(dish_name, k=3)
                    title = next(
                        (
                            d.metadata["recipe_title"]
                            for d in docs
                            if d.metadata.get("recipe_title") in candidates
                        ),
                        candidates[0],
                    )

                parent = await repository.find_by_recipe_id(title)
                return (parent.recipe_id, parent.content) if parent else None

        except Exception as e:
            logger.error(f"❌ 菜名模糊匹配失败: {e}")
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
