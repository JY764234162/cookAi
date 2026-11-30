"""
RAG 管道：将菜品和技巧文档入库到 Milvus（子块）和 PostgreSQL（父块）
参考 hm-insurance 的父子块分离设计
"""
from typing import Optional
from pathlib import Path
from uuid import uuid4
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)
from langchain_community.embeddings import DashScopeEmbeddings, OllamaEmbeddings
from langchain_milvus import Milvus, BM25BuiltInFunction
from langchain_core.documents import Document
from pymilvus import MilvusClient

from app.core.config import settings
from app.core.logging import get_logger
from app.rag.markdown_loader import MarkdownRecipeLoader, MarkdownTipLoader
from app.rag.models import RecipeChunk, TipChunk
from app.rag.repository import RecipeChunkRepository, TipChunkRepository
from app.infra.database import AsyncSessionFactory

logger = get_logger(__name__)


def get_embeddings():
    """根据配置获取嵌入模型实例"""
    provider = settings.rag.embedding_provider.lower()

    if provider == "ollama":
        return OllamaEmbeddings(
            model=settings.rag.embedding_model,
            base_url=settings.rag.ollama_base_url
        )
    elif provider == "dashscope":
        return DashScopeEmbeddings(
            model=settings.rag.embedding_model
        )
    else:
        raise ValueError(f"Unsupported embedding provider: {provider}. Use 'ollama' or 'dashscope'")


class RAGPipeline:
    """RAG 管道：数据加载、父子块分离、向量化、双存储"""

    def __init__(self):
        self.embeddings = get_embeddings()

        # 按 markdown 标题切分父块
        self.parent_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[
                ("#", "h1"),
                ("##", "h2"),
                ("###", "h3"),
            ],
            strip_headers=False,
        )

        # 递归切分子块（优化了中文菜谱的切分符）
        self.child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=100,
            separators=["\n## ", "\n### ", "\n\n", "\n", "。", "；", ";", "，", ",", " ", ""],
            keep_separator="end",
        )
        self.milvus_client = MilvusClient(url=settings.rag.milvus_url)

    def load_recipes(self, dishes_dir: Path) -> tuple[list[RecipeChunk], list[Document]]:
        """加载菜品，转换为父块和子块"""
        recipes = MarkdownRecipeLoader.load_all_recipes(dishes_dir)
        parent_chunks = []
        child_chunks = []

        for recipe in recipes:
            # 1. 创建父块（完整菜品内容）
            parent_id = str(uuid4())
            parent = RecipeChunk(
                id=parent_id,
                recipe_id=recipe.title,
                title=recipe.title,
                category=recipe.category,
                difficulty=recipe.difficulty,
                calories=recipe.calories,
                content=recipe.content
            )
            parent_chunks.append(parent)

            # 2. 按标题切分子块（两层：先按标题，再按句子）
            sections = self.parent_splitter.split_text(recipe.content)

            for section_idx, section in enumerate(sections):
                # 进一步递归切分子块
                sub_children = self.child_splitter.split_documents([section])

                for chunk_idx, chunk in enumerate(sub_children):
                    # 添加元数据：parent_id、源信息、菜品元数据
                    chunk.metadata = {
                        "source": "recipe",
                        "parent_id": parent_id,
                        "recipe_title": recipe.title,
                        "category": recipe.category,
                        "difficulty": recipe.difficulty or "未知",
                        "calories": recipe.calories or "未知",
                        "section_index": section_idx,
                        "chunk_index": chunk_idx,
                    }
                    child_chunks.append(chunk)

        logger.info(f"✅ 加载菜品：{len(recipes)} 道，分块后共 {len(child_chunks)} 个子块")
        return parent_chunks, child_chunks

    def load_tips(self, tips_dir: Path) -> tuple[list[TipChunk], list[Document]]:
        """加载技巧，转换为父块和子块"""
        tips = MarkdownTipLoader.load_all_tips(tips_dir)
        parent_chunks = []
        child_chunks = []

        for tip in tips:
            # 1. 创建父块（完整技巧内容）
            parent_id = str(uuid4())
            parent = TipChunk(
                id=parent_id,
                tip_id=tip.title,
                title=tip.title,
                category=tip.category,
                content=tip.content
            )
            parent_chunks.append(parent)

            # 2. 按标题切分子块（两层：先按标题，再按句子）
            sections = self.parent_splitter.split_text(tip.content)

            for section_idx, section in enumerate(sections):
                # 进一步递归切分子块
                sub_children = self.child_splitter.split_documents([section])

                for chunk_idx, chunk in enumerate(sub_children):
                    # 添加元数据：parent_id、源信息、技巧元数据
                    chunk.metadata = {
                        "source": "tip",
                        "parent_id": parent_id,
                        "tip_title": tip.title,
                        "category": tip.category,
                        "section_index": section_idx,
                        "chunk_index": chunk_idx,
                    }
                    child_chunks.append(chunk)

        logger.info(f"✅ 加载技巧：{len(tips)} 篇，分块后共 {len(child_chunks)} 个子块")
        return parent_chunks, child_chunks

    def save_child_chunks(
        self,
        child_chunks: list[Document],
        collection_name: str = None
    ) -> str:
        """将子块入库到 Milvus（支持混合检索：稠密 + 稀疏向量）"""
        collection_name = collection_name or settings.rag.collection_name
        try:
            # Collection存在时，删除所有旧子块（因为菜谱可能会变化）
            if self.milvus_client.has_collection(collection_name):
                try:
                    self.milvus_client.delete(collection_name, f"")
                except Exception:
                    # 如果删除失败可能是因为 Collection 不存在或已为空，忽略
                    pass

            # 创建支持混合检索的 Vectorstore
            # BM25BuiltInFunction: 稀疏向量检索（全文搜索）
            # embedding: 稠密向量检索（语义搜索）
            vectorstore = Milvus.from_documents(
                documents=child_chunks,
                embedding=self.embeddings,
                collection_name=collection_name,
                builtin_function=BM25BuiltInFunction(
                    analyzer_params={"type": "chinese"}
                ),
                vector_field=["dense", "sparse"],
                connection_args={"uri": settings.rag.milvus_url},
                auto_id=True,
            )

            logger.info(f"✅ 子块已入库到 Milvus collection: {collection_name}")
            logger.info(f"   子块总数：{len(child_chunks)}")
            logger.info(f"   检索模式：混合（稠密向量 + 稀疏向量 BM25）")
            return collection_name

        except Exception as e:
            logger.error(f"❌ 子块入库失败: {e}")
            raise

    async def save_recipe_parents(
        self,
        parent_chunks: list[RecipeChunk]
    ) -> None:
        """将菜品父块入库到 PostgreSQL"""
        try:
            async with AsyncSessionFactory() as session:
                async with session.begin():
                    repository = RecipeChunkRepository(session)
                    # 删除同名菜品的旧数据
                    for chunk in parent_chunks:
                        await repository.delete_by_recipe_id(chunk.recipe_id)
                    # 添加新父块
                    repository.add_all(parent_chunks)

            logger.info(f"✅ 菜品父块已入库到 PostgreSQL")
            logger.info(f"   父块总数：{len(parent_chunks)}")
        except Exception as e:
            logger.error(f"❌ 菜品父块入库失败: {e}")
            raise

    async def save_tip_parents(
        self,
        parent_chunks: list[TipChunk]
    ) -> None:
        """将技巧父块入库到 PostgreSQL"""
        try:
            async with AsyncSessionFactory() as session:
                async with session.begin():
                    repository = TipChunkRepository(session)
                    # 删除同名技巧的旧数据
                    for chunk in parent_chunks:
                        await repository.delete_by_tip_id(chunk.tip_id)
                    # 添加新父块
                    repository.add_all(parent_chunks)

            logger.info(f"✅ 技巧父块已入库到 PostgreSQL")
            logger.info(f"   父块总数：{len(parent_chunks)}")
        except Exception as e:
            logger.error(f"❌ 技巧父块入库失败: {e}")
            raise

    def retrieve(
        self,
        query: str,
        k: int = 5,
        collection_name: str = None
    ) -> list[Document]:
        """从 Milvus 检索相关子块"""
        collection_name = collection_name or settings.rag.collection_name
        try:
            vectorstore = Milvus(
                embedding_function=self.embeddings,
                collection_name=collection_name,
                connection_args={"uri": settings.rag.milvus_url}
            )

            docs = vectorstore.similarity_search(query, k=k)
            return docs

        except Exception as e:
            logger.error(f"❌ 检索失败: {e}")
            return []


async def run_full_ingest(
    howtocook_dishes_dir: Path,
    howtocook_tips_dir: Path,
    collection_name: str = None
):
    """完整的入库流程：父块 → PostgreSQL，子块 → Milvus"""
    collection_name = collection_name or settings.rag.collection_name
    pipeline = RAGPipeline()

    # 1. 加载菜品和技巧，分离父子块
    recipe_parents, recipe_children = pipeline.load_recipes(howtocook_dishes_dir)
    tip_parents, tip_children = pipeline.load_tips(howtocook_tips_dir)

    # 2. 合并子块，入库到 Milvus
    all_child_chunks = recipe_children + tip_children
    pipeline.save_child_chunks(all_child_chunks, collection_name)

    # 3. 父块分别入库到 PostgreSQL
    await pipeline.save_recipe_parents(recipe_parents)
    await pipeline.save_tip_parents(tip_parents)

    logger.info(f"\n✅ 知识库构建完成！")
    logger.info(f"   菜品：{len(recipe_parents)} 道 → {len(recipe_children)} 个子块")
    logger.info(f"   技巧：{len(tip_parents)} 篇 → {len(tip_children)} 个子块")
    logger.info(f"   总子块数：{len(all_child_chunks)}")
    logger.info(f"   Milvus Collection：{collection_name}")

    return pipeline, collection_name
