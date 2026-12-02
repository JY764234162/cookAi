# CookAI 后端镜像（FastAPI + LangGraph）
FROM python:3.14-slim

WORKDIR /app

# uv 安装依赖（uv.lock 锁定版本，pyproject 已配置清华镜像源）
# 通过 pip 从清华源装 uv，避免依赖 ghcr.io（国内拉取困难）
RUN pip install --no-cache-dir uv -i https://pypi.tuna.tsinghua.edu.cn/simple
COPY pyproject.toml uv.lock ./
# 加大超时与重试，容忍网络抖动
ENV UV_HTTP_TIMEOUT=300
RUN uv sync --frozen --no-dev --no-install-project || uv sync --frozen --no-dev --no-install-project

# 应用代码 + 知识库源文件（容器内可执行入库脚本）
COPY app ./app
COPY scripts ./scripts
COPY dishes ./dishes

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

EXPOSE 8002
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]
