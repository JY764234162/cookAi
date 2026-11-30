# CookAI 后端服务

基于 RAG 的烹饪AI助手后端 - LangGraph + Milvus + DeepSeek LLM

## 快速开始

### 1. 环境准备

**系统要求**:
- Python >= 3.14
- PostgreSQL 16+
- Milvus 3.0+
- Ollama (用于嵌入模型)

**外部服务**:
- DeepSeek API key (申请: https://platform.deepseek.com)

### 2. 本地开发

```bash
# 创建虚拟环境并安装依赖
uv sync

# 激活虚拟环境
source .venv/bin/activate  # macOS/Linux
# 或 .venv\Scripts\activate  # Windows

# 配置 .env 文件
cp .env.example .env
# 编辑 .env，填入正确的配置

# 启动开发服务器
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8002
```

### 3. 知识库构建

```bash
# 确保 Milvus 和 Ollama 运行

# 执行数据入库脚本
python scripts/ingest_recipes.py
```

### 4. Docker Compose 部署（可选）

```bash
# 进入 deploy 目录（如果需要）
cd ../deploy

# 启动所有依赖服务
docker compose up -d

# 检查服务状态
docker compose ps

# 查看日志
docker compose logs -f cookai-backend
```

## 项目结构

```
cookai-backend/
├── app/
│   ├── main.py                      # FastAPI 入口
│   ├── core/
│   │   ├── config.py               # 配置管理
│   │   ├── exceptions.py           # 异常定义
│   │   └── logging.py              # 日志配置
│   ├── agents/                      # LangGraph 工作流
│   │   ├── orchestrator.py         # 主编排
│   │   ├── intent_router.py        # 意图识别
│   │   ├── cooking_advisor.py      # 烹饪 Agent
│   │   ├── tools.py                # 工具定义
│   │   └── schemas.py              # 数据模型
│   ├── modules/
│   │   ├── cook_chat/              # 聊天接口
│   │   │   ├── service.py
│   │   │   └── router.py
│   │   └── recipe/                 # 菜谱服务
│   ├── rag/
│   │   ├── markdown_loader.py      # 数据加载器
│   │   ├── pipeline.py             # 向量化管道
│   │   ├── retriever.py            # 检索器
│   │   └── __init__.py
│   ├── infra/
│   │   └── database.py             # 数据库配置
│   ├── common/
│   │   └── models.py               # SQLAlchemy 基类
│   └── ...
├── scripts/
│   └── ingest_recipes.py           # 数据入库脚本
├── notebooks/                      # Jupyter 笔记本
├── pyproject.toml                  # 依赖管理
├── .env.example                    # 环境变量示例
└── README.md                       # 本文件
```

## API 文档

启动服务后访问: http://127.0.0.1:8002/docs (Swagger UI)

### 主要端点

#### POST `/api/cook-chat/message`

发送聊天消息

**请求**:
```json
{
  "message": "怎样做番茄鸡蛋面？",
  "stream": false
}
```

**响应**:
```json
{
  "reply": "番茄鸡蛋面是一道简单快手菜...",
  "status": "success"
}
```

#### POST `/api/cook-chat/message/stream`

流式发送聊天消息（SSE）

**响应**: Server-Sent Events 流

#### GET `/api/cook-chat/health`

健康检查

**响应**:
```json
{
  "status": "healthy",
  "service": "cook-chat"
}
```

## 工作流架构

```
用户消息
   ↓
Orchestrator (主编排)
   ↓
IntentRouter (意图识别)
   ├─ 寒暄 → 固定回复 → END
   └─ 业务 → CookingAdvisor (RAG Agent)
           ├─ search_recipes
           ├─ get_recipe_details
           ├─ search_cooking_tips
           ├─ search_by_ingredients
           └─ search_by_category
           ↓
        AI 回复 → END
```

## 核心模块说明

### RAG 系统

- **数据加载**: `MarkdownRecipeLoader` / `MarkdownTipLoader`
- **向量化**: OllamaEmbeddings (qwen2.5-embedding)
- **向量库**: Milvus (混合检索: Dense + Sparse)
- **检索**: `CookingRetriever`

### Agent 系统

- **LLM**: DeepSeek Chat Model
- **工具**: 5 个烹饪工具
- **编排**: LangGraph StateGraph

## 常见问题

**Q: 如何修改嵌入模型？**

A: 修改 `.env` 中的 `EMBEDDING_MODEL`，确保 Ollama 中有对应模型。

**Q: 能否使用其他 LLM？**

A: 可以。修改 `app/agents/cooking_advisor.py` 中的 `init_chat_model()` 调用。

**Q: 知识库入库失败？**

A: 检查以下几点：
1. Milvus 服务是否运行: `telnet 127.0.0.1 19530`
2. Ollama 是否运行: `curl http://127.0.0.1:11434/api/tags`
3. HowToCook 数据源路径是否正确

**Q: 如何调试 Agent 执行？**

A: 在 Jupyter 中运行脚本测试：
```python
from app.agents import CookingAgentState, init_cooking_orchestrator
from langchain_core.messages import HumanMessage

orchestrator = await init_cooking_orchestrator()
state = CookingAgentState(messages=[HumanMessage(content="怎样做红烧肉？")])
result = await orchestrator.ainvoke(state)
print(result.messages[-1])
```

## 开发指南

### 添加新工具

1. 在 `app/agents/tools.py` 中定义新工具
2. 添加到 `COOKING_TOOLS` 列表
3. 在 `cooking_advisor.py` 中更新系统提示词

### 修改意图识别

编辑 `app/agents/intent_router.py`:
- 添加规则匹配模式
- 或修改 LLM 提示词

### 扩展 RAG 检索

编辑 `app/rag/retriever.py`:
- 添加新的检索方法
- 支持过滤、排序等功能

## 部署建议

### 生产环境

1. 使用 PostgreSQL 官方镜像
2. 使用 Milvus 集群模式
3. 配置 Ollama 专用 GPU
4. 在 Docker 中运行后端

### 性能优化

1. 调整 Milvus 检索参数（k 值、搜索范围）
2. 实现 LLM 响应缓存
3. 使用异步数据库连接池
4. 定期维护向量索引

## 相关链接

- [LangGraph 文档](https://langchain-ai.github.io/langgraph/)
- [Milvus 文档](https://milvus.io/)
- [DeepSeek API](https://platform.deepseek.com/)
- [Ollama](https://ollama.ai/)

## 许可证

MIT
