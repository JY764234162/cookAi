# CookAI - 基于RAG的厨房AI助手

完整的 AI 烹饪助手系统，集成 LangGraph、Milvus、DeepSeek LLM，包含后端服务和前端应用。

## 📋 项目概览

```
gitproject/
├── HowToCook/              # 数据源（375 道菜谱 + 19 个技巧）
├── cookAI/                 # 🎯 CookAI 完整项目
│   ├── backend/            # 后端服务（FastAPI + LangGraph + RAG）
│   ├── frontend/           # 前端应用（React + TypeScript + Ant Design）
│   └── ...
└── README.md              # 本文件
```

## 🎯 核心功能

- 🍳 菜谱搜索与查询（375+ 道菜品）
- 💬 实时聊天对话（LangGraph 编排）
- 🧑‍🍳 烹饪建议与技巧（19+ 个技巧）
- 🔍 RAG 智能检索（Milvus 向量库）
- 🤖 意图识别与路由（LLM + 规则混合）
- 📱 现代化响应式 UI（Ant Design 5）

## 🚀 快速启动

### 前置要求

**必需**:
- Python 3.14+ (后端)
- Node.js 18+ (前端)
- PostgreSQL 16+
- Milvus 3.0+
- Ollama (嵌入模型)
- DeepSeek API Key

**推荐**:
- Docker & Docker Compose
- GPU (用于 Ollama)

### 1️⃣ 启动依赖服务（Docker Compose）

```bash
# 进入 deploy 目录
cd deploy

# 启动所有服务：PostgreSQL, Milvus, MinIO 等
docker compose up -d

# 检查状态
docker compose ps

# 查看日志
docker compose logs -f
```

### 2️⃣ 启动 Ollama 嵌入模型

```bash
# 确保 Ollama 已安装并运行
ollama serve

# 在另一个终端拉取嵌入模型
ollama pull qwen2.5-embedding:0.6b
```

### 3️⃣ 后端服务

```bash
cd cookAI/backend

# 安装依赖
uv sync

# 激活虚拟环境
source .venv/bin/activate

# 配置环境变量
cp .env.example .env
# 编辑 .env，填入 DeepSeek API Key 等

# 构建知识库（入库菜谱和技巧）
python scripts/ingest_recipes.py

# 启动开发服务器
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8002

# 访问 http://127.0.0.1:8002/docs 查看 API 文档
```

### 4️⃣ 前端应用

```bash
cd cookAI/frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev

# 访问 http://127.0.0.1:5173
```

## 📊 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                     CookAI Frontend                         │
│           (React + TypeScript + Ant Design 5)              │
│  - 聊天界面 / 菜谱展示 / 实时流式响应                        │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP + SSE
                           ▼
┌─────────────────────────────────────────────────────────────┐
│               CookAI Backend (FastAPI)                      │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  LangGraph Orchestrator (主编排)                     │   │
│  │  ├─ IntentRouter (意图识别)                         │   │
│  │  │   ├─ 规则匹配                                   │   │
│  │  │   └─ LLM 识别                                   │   │
│  │  └─ CookingAdvisor (RAG Agent)                      │   │
│  │      ├─ search_recipes                            │   │
│  │      ├─ get_recipe_details                        │   │
│  │      ├─ search_cooking_tips                       │   │
│  │      ├─ search_by_ingredients                     │   │
│  │      └─ search_by_category                        │   │
│  └──────────────────────────────────────────────────────┘   │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  RAG 系统                                            │   │
│  │  ├─ 数据加载 (MarkdownLoader)                      │   │
│  │  ├─ 向量化 (OllamaEmbeddings)                      │   │
│  │  ├─ 向量库 (Milvus)                                │   │
│  │  └─ 检索器 (CookingRetriever)                      │   │
│  └──────────────────────────────────────────────────────┘   │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  外部依赖                                            │   │
│  │  ├─ DeepSeek LLM (聊天模型)                        │   │
│  │  ├─ PostgreSQL (会话存储)                          │   │
│  │  └─ Milvus (向量数据库)                            │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

## 🏗️ 项目结构详解

### 后端 (cookAI/backend)

```
cookAI/backend/
├── app/
│   ├── main.py                    # FastAPI 应用入口
│   ├── core/
│   │   ├── config.py             # Pydantic Settings 配置
│   │   ├── exceptions.py         # 自定义异常
│   │   └── logging.py            # 日志设置
│   ├── agents/                    # LangGraph 工作流核心
│   │   ├── orchestrator.py       # 主 StateGraph 编排
│   │   ├── intent_router.py      # 意图识别路由器
│   │   ├── cooking_advisor.py    # 烹饪 Agent (RAG)
│   │   ├── tools.py              # 5 个工具定义
│   │   └── schemas.py            # 数据模型 (State)
│   ├── modules/
│   │   ├── cook_chat/
│   │   │   ├── service.py        # 聊天业务逻辑
│   │   │   └── router.py         # FastAPI 路由
│   │   └── recipe/               # 菜谱相关服务
│   ├── rag/                       # RAG 核心模块
│   │   ├── markdown_loader.py    # 数据加载器
│   │   ├── pipeline.py           # 入库管道
│   │   ├── retriever.py          # 检索器
│   │   └── __init__.py
│   ├── infra/
│   │   └── database.py           # SQLAlchemy 配置
│   ├── common/
│   │   └── models.py             # Base + Mixin
│   └── ...
├── scripts/
│   └── ingest_recipes.py         # 数据入库脚本
├── notebooks/                    # Jupyter 笔记本
├── pyproject.toml               # 依赖声明
├── .env.example                 # 环境变量模板
└── README.md
```

### 前端 (cookAI/frontend)

```
cookAI/frontend/
├── src/
│   ├── components/
│   │   └── ChatBox.tsx          # 聊天框组件
│   ├── pages/
│   │   └── ChatPage.tsx         # 主聊天页面
│   ├── services/
│   │   └── cookAIService.ts     # API 客户端
│   ├── hooks/
│   │   └── useChatStore.ts      # Zustand 状态管理
│   ├── styles/
│   │   ├── index.css            # 全局样式
│   │   ├── ChatPage.module.css
│   │   └── ChatBox.module.css
│   ├── App.tsx                  # 主应用
│   └── main.tsx                 # 入口点
├── index.html                   # HTML 模板
├── vite.config.ts               # Vite 配置
├── tsconfig.json                # TypeScript 配置
├── package.json
└── README.md
```

## 📝 API 端点

### 聊天接口

#### POST `/api/cook-chat/message`
发送聊天消息（普通模式）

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
  "reply": "番茄鸡蛋面是一道简单又营养的快手菜...",
  "status": "success"
}
```

#### POST `/api/cook-chat/message/stream`
流式聊天消息（SSE）

**响应**: Server-Sent Events

#### GET `/api/cook-chat/health`
健康检查

**响应**:
```json
{
  "status": "healthy",
  "service": "cook-chat"
}
```

## 🔄 工作流流程

### 用户交互流程

1. 用户在前端输入问题（如"怎样做红烧肉？"）
2. 前端通过 HTTP 发送到后端 `/api/cook-chat/message`
3. 后端 **Orchestrator** 接收消息
4. **IntentRouter** 进行意图识别
   - 若是寒暄 → 直接返回固定回复
   - 若是业务问题 → 路由到 **CookingAdvisor**
5. **CookingAdvisor Agent** 执行
   - 分析用户需求
   - 调用相应工具（RAG 检索）
   - 获取相关菜谱/技巧
   - LLM 生成回复
6. 后端返回 AI 生成的回复
7. 前端实时显示回复内容

### 意图识别规则

| 关键词 | 意图 | 工具 |
|-------|------|------|
| "怎么做", "菜谱" | recipe_search | search_recipes |
| "食材", "有XX" | search_by_ingredients | search_by_ingredients |
| "技巧", "窍门" | cooking_tips | search_cooking_tips |
| "快手", "10分钟" | quick_recipe | search_recipes (过滤) |
| "分类", "肉菜" | search_by_category | search_by_category |

## 🛠️ 开发指南

### 添加新的做菜工具

**步骤**:

1. 在 `app/agents/tools.py` 中定义新工具：

```python
@tool
async def new_cooking_tool(param: str) -> str:
    """工具描述"""
    retriever = await get_retriever()
    # 实现逻辑
    return result
```

2. 添加到 `COOKING_TOOLS` 列表

3. 更新 `cooking_advisor.py` 中的系统提示词

### 修改意图识别逻辑

编辑 `app/agents/intent_router.py`:

```python
# 添加规则匹配
if "关键词" in message_lower:
    return Intent.YOUR_INTENT

# 或修改 LLM 提示词
prompt = f"""
你是意图识别器...
"""
```

### 扩展前端功能

在 `src/components` 中添加新组件，然后在 `ChatPage.tsx` 中引入。

## 🚨 常见问题

**Q: 启动后报错 "无法连接到 Milvus"**

A: 确保 Milvus 已启动。运行 `docker compose logs milvus` 查看日志。

**Q: 知识库入库很慢**

A: 这是正常的。375 道菜 + 19 个技巧，分块后约 2000+ 文档，需要向量化和入库。可在 `ingest_recipes.py` 中调整批处理大小。

**Q: 前端无法连接后端**

A: 检查以下几点：
1. 后端是否运行: `curl http://127.0.0.1:8002/api/health`
2. CORS 是否配置正确
3. Vite 代理是否正确: `vite.config.ts` 中的 `/api` 配置

**Q: DeepSeek API 配额用完了**

A: 修改 `CHAT_MODEL` 为其他模型，或调整 Agent 的系统提示词以减少 token 消耗。

## 📚 相关文档

- [LangGraph 官方文档](https://langchain-ai.github.io/langgraph/)
- [Milvus 官方文档](https://milvus.io/)
- [DeepSeek API 文档](https://platform.deepseek.com/)
- [Ollama 官方网站](https://ollama.ai/)
- [FastAPI 文档](https://fastapi.tiangolo.com/)
- [React 文档](https://react.dev/)

## 📄 许可证

MIT

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

## 📞 联系方式

如有问题，请通过以下方式联系：
- 提交 Issue
- 发送邮件

---

**最后更新**: 2024-11-30
