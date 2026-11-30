"""
RAG 管道：将菜品和技巧文档入库到 Milvus
"""
from typing import Optional
from pathlib import Path
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import DashScopeEmbeddings, OllamaEmbeddings
from langchain_milvus import Milvus
from langchain_core.documents import Document
from pymilvus import MilvusClient, connections, Collection
import hashlib

from app.core.config import settings
from app.rag.markdown_loader import MarkdownRecipeLoader, MarkdownTipLoader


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
    """RAG 管道：数据加载、分块、向量化、入库"""

    def __init__(self):
        self.embeddings = get_embeddings()
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=800,
            chunk_overlap=200,
            separators=["\n## ", "\n- ", "\n", " ", ""]
        )
        self.milvus_client = MilvusClient(url=settings.rag.milvus_url)

    def load_recipes(self, dishes_dir: Path) -> list[Document]:
        """加载菜品，转换为 LangChain Document"""
        recipes = MarkdownRecipeLoader.load_all_recipes(dishes_dir)
        documents = []

        for recipe in recipes:
            # 为菜品内容分块
            chunks = self.text_splitter.split_text(recipe.content)

            for i, chunk in enumerate(chunks):
                doc = Document(
                    page_content=chunk,
                    metadata={
                        "source": "recipe",
                        "title": recipe.title,
                        "category": recipe.category,
                        "difficulty": recipe.difficulty,
                        "calories": recipe.calories,
                        "chunk_index": i,
                        "document_id": self._generate_doc_id(recipe.title, i)
                    }
                )
                documents.append(doc)

        print(f"✅ 加载菜品：{len(recipes)} 道，分块后共 {len(documents)} 个文档")
        return documents

    def load_tips(self, tips_dir: Path) -> list[Document]:
        """加载技巧，转换为 LangChain Document"""
        tips = MarkdownTipLoader.load_all_tips(tips_dir)
        documents = []

        for tip in tips:
            chunks = self.text_splitter.split_text(tip.content)

            for i, chunk in enumerate(chunks):
                doc = Document(
                    page_content=chunk,
                    metadata={
                        "source": "tip",
                        "title": tip.title,
                        "category": tip.category,
                        "chunk_index": i,
                        "document_id": self._generate_doc_id(tip.title, i)
                    }
                )
                documents.append(doc)

        print(f"✅ 加载技巧：{len(tips)} 篇，分块后共 {len(documents)} 个文档")
        return documents

    def ingest_to_milvus(
        self,
        documents: list[Document],
        collection_name: str = None
    ) -> str:
        """将文档入库到 Milvus"""
        collection_name = collection_name or settings.rag.collection_name
        try:
            # 使用 LangChain 的 Milvus 集成
            vectorstore = Milvus.from_documents(
                documents=documents,
                embedding=self.embeddings,
                collection_name=collection_name,
                connection_args={"uri": settings.rag.milvus_url}
            )

            print(f"✅ 已入库到 Milvus collection: {collection_name}")
            print(f"   文档总数：{len(documents)}")
            return collection_name

        except Exception as e:
            print(f"❌ 入库失败: {e}")
            raise

    def retrieve(
        self,
        query: str,
        k: int = 5,
        collection_name: str = None
    ) -> list[Document]:
        """从 Milvus 检索相关文档"""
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
            print(f"❌ 检索失败: {e}")
            return []

    @staticmethod
    def _generate_doc_id(title: str, chunk_index: int) -> str:
        """生成文档唯一ID"""
        content = f"{title}_{chunk_index}"
        return hashlib.md5(content.encode()).hexdigest()


async def run_full_ingest(
    howtocook_dishes_dir: Path,
    howtocook_tips_dir: Path,
    collection_name: str = None
):
    """完整的入库流程"""
    collection_name = collection_name or settings.rag.collection_name
    pipeline = RAGPipeline()

    # 1. 加载菜品和技巧
    recipe_docs = pipeline.load_recipes(howtocook_dishes_dir)
    tip_docs = pipeline.load_tips(howtocook_tips_dir)

    # 2. 合并文档
    all_docs = recipe_docs + tip_docs

    # 3. 入库到 Milvus
    collection_name = pipeline.ingest_to_milvus(all_docs, collection_name)

    print(f"\n✅ 知识库构建完成！")
    print(f"   总文档数：{len(all_docs)}")
    print(f"   集合名称：{collection_name}")

    return pipeline, collection_name
