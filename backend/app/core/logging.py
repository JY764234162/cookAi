"""日志配置"""
import logging
import sys
from pathlib import Path

from app.core.config import settings


def get_logger(name: str) -> logging.Logger:
    """获取日志记录器"""
    logger = logging.getLogger(name)

    # 如果已配置过，直接返回
    if logger.handlers:
        return logger

    # 设置日志级别
    log_level = getattr(logging, settings.logging.level.upper(), logging.INFO)
    logger.setLevel(log_level)

    # 创建控制台处理器
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(log_level)

    # 创建格式化器
    formatter = logging.Formatter(
        fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    handler.setFormatter(formatter)
    logger.addHandler(handler)

    return logger


def get_rag_logger() -> logging.Logger:
    """RAG 检索调试日志：独立写入本地文件 backend/logs/rag.log（不输出到控制台）"""
    logger = logging.getLogger("rag_debug")

    if logger.handlers:
        return logger

    log_dir = Path(__file__).resolve().parents[2] / "logs"  # backend/logs
    log_dir.mkdir(exist_ok=True)

    handler = logging.FileHandler(log_dir / "rag.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        fmt="%(asctime)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))

    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    logger.propagate = False  # 不向 root 传播，避免混入控制台

    return logger
