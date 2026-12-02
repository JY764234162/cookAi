from pathlib import Path

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 以当前文件为基准，找向上2级的父目录，也就是项目的根目录
APP_ROOT = Path(__file__).resolve().parents[2]

class EnvSettings(BaseSettings):
    """公共settings，配置.env文件位置"""
    model_config = SettingsConfigDict(
        env_file=(APP_ROOT / ".env",),
        env_file_encoding="utf-8",
        extra="ignore",
    )

class AppSettings(EnvSettings):
    """应用相关设置"""
    name: str = Field(alias="APP_NAME", default="CookAI")
    host: str = Field(alias="APP_HOST", default="127.0.0.1")
    port: int = Field(alias="APP_PORT", default=8002)
    debug: bool = Field(alias="APP_DEBUG", default=True)

class DatabaseSettings(EnvSettings):
    """数据库相关设置"""
    host: str = Field(alias="DB_HOST", default="127.0.0.1")
    port: int = Field(alias="DB_PORT", default=5432)
    name: str = Field(alias="DB_NAME", default="insurance")
    user: str = Field(alias="DB_USER", default="insurance")
    password: str = Field(alias="DB_PASSWORD", default="insurance123")
    echo: bool = Field(alias="DB_ECHO", default=False)
    pool_size: int = Field(alias="DB_POOL_SIZE", default=5)
    max_overflow: int = Field(alias="DB_MAX_OVERFLOW", default=10)
    pool_timeout: int = Field(alias="DB_POOL_TIMEOUT", default=30)
    pool_recycle: int = Field(alias="DB_POOL_RECYCLE", default=1800)

    @computed_field
    @property
    def url(self) -> str:
        return f"postgresql+asyncpg://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"

    @computed_field
    @property
    def checkpoint_url(self) -> str:
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"

class LLMSettings(EnvSettings):
    """模型相关配置"""
    api_key: str = Field(alias="DEEPSEEK_API_KEY")
    chat_model: str = Field(alias="CHAT_MODEL", default="deepseek-v4-flash")

class JWTSettings(EnvSettings):
    """JWT 认证配置"""
    secret_key: str = Field(alias="JWT_SECRET_KEY", default="cookai-dev-secret-change-in-production")
    expire_days: int = Field(alias="JWT_EXPIRE_DAYS", default=7)

class LoggingSettings(EnvSettings):
    """日志相关配置"""
    level: str = Field(alias="LOGGING_LEVEL", default="INFO")

class RAGSettings(EnvSettings):
    """RAG相关配置"""
    milvus_host: str = Field(alias="MILVUS_HOST", default="127.0.0.1")
    milvus_port: int = Field(alias="MILVUS_PORT", default=19530)
    embedding_provider: str = Field(alias="EMBEDDING_PROVIDER", default="dashscope")
    embedding_model: str = Field(alias="EMBEDDING_MODEL", default="qwen3.7-text-embedding-flash")
    ollama_base_url: str = Field(alias="OLLAMA_BASE_URL", default="http://127.0.0.1:11434")
    dashscope_api_key: str = Field(alias="DASHSCOPE_API_KEY", default="")
    dashscope_base_url: str = Field(alias="DASHSCOPE_BASE_URL", default="https://dashscope.aliyuncs.com/api/v1")
    collection_name: str = Field(alias="MILVUS_COLLECTION_NAME", default="cooking_knowledge")
    table_suffix: str = Field(alias="RAG_TABLE_SUFFIX", default="")  # 父块表名后缀（多 embedding 数据并存用）
    # Rerank：milvus（服务端 DashScope）/ ollama（本地 LLM 打分）/ none（关闭）
    rerank_provider: str = Field(alias="RERANK_PROVIDER", default="milvus")
    rerank_model: str = Field(alias="RERANK_MODEL", default="qwen3.7-text-rerank")

    @computed_field
    @property
    def milvus_url(self) -> str:
        return f"http://{self.milvus_host}:{self.milvus_port}"

class Settings:
    """全局设置"""
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance.app = AppSettings()
            cls._instance.database = DatabaseSettings()
            cls._instance.llm = LLMSettings()
            cls._instance.jwt = JWTSettings()
            cls._instance.logging = LoggingSettings()
            cls._instance.rag = RAGSettings()
        return cls._instance

# 单例模式
settings = Settings()
