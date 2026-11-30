"""
RAG 模块初始化
"""
from app.rag.retriever import get_retriever, CookingRetriever
from app.rag.pipeline import RAGPipeline, run_full_ingest
from app.rag.markdown_loader import (
    MarkdownRecipeLoader,
    MarkdownTipLoader,
    RecipeDocument,
    TipDocument
)

__all__ = [
    "get_retriever",
    "CookingRetriever",
    "RAGPipeline",
    "run_full_ingest",
    "MarkdownRecipeLoader",
    "MarkdownTipLoader",
    "RecipeDocument",
    "TipDocument"
]
