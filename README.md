# CookAI - 基于 RAG 的厨房 AI 助手

完整的 AI 烹饪助手系统：FastAPI + LangGraph 后端，React + TypeScript + Ant Design 5 前端，知识库来自 HowToCook 的 375 道菜谱（`backend/dishes/`）。

## 🎯 核心功能

- 🍳 菜谱问答（RAG 父子块检索：父块存 PostgreSQL，子块向量存 Milvus）
- 🔍 混合检索（稠密向量 + BM25 稀疏，可配置 Rerank：Milvus 服务端 / Ollama 本地）
- 👨‍🍳 做菜模式（分步引导：逐步推送、上一步/下一步、做菜中随时提问）
- 🥬 食材反查（有食材 → 能做什么菜）、菜品推荐
- 🧠 长期记忆（自动提取口味/忌口/厨具等偏好，生成回答时注入；主动记忆需人工确认）
- ⏪ 时光回溯（编辑历史消息，从旧 checkpoint 分叉重跑）
- 👍 消息反馈闭环（👍/👎 + 点踩原因，bad case 一键导出反哺评测集）
- 📊 离线评测（意图识别准确率 + 检索命中率）
- 💬 流式对话（裸文本流 + 断点续流，刷新页面不丢生成进度）

## 🚀 快速启动

### 前置要求

- Docker & Docker Compose（PostgreSQL 16 / Milvus / etcd / MinIO / Caddy）
- Python 3.14+（后端本地开发，uv 管理依赖）
- Node.js 18+（前端本地开发）
- Ollama（嵌入模型，可跑在局域网主机）或 DashScope API Key
- DeepSeek API Key

### 1️⃣ 一键启动（Docker Compose）

```bash
cd deploy

# 启动全部服务：PostgreSQL, Milvus, etcd, MinIO, Attu, backend, frontend, Caddy
docker compose up -d

# 重建并重启某个服务（代码更新后）
docker compose up -d --build backend
docker compose up -d --build frontend
```

Caddy 接管 80/443，自动申请 HTTPS 证书并把 HTTP 重定向到 HTTPS（域名在 `deploy/Caddyfile` 中配置）。

### 2️⃣ 本地开发

```bash
# 依赖服务（数据库/向量库）
cd deploy && docker compose up -d postgres milvus etcd minio

# 后端（backend/ 目录，端口 8002）
cd backend
uv sync
cp .env.example .env          # 填入 DeepSeek API Key 等
.venv/bin/python scripts/ingest_recipes.py   # 知识库入库（菜谱 → PG 父块 + Milvus 子块）
.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8002

# 前端（frontend/ 目录，端口 5173，/api 代理到 127.0.0.1:8002）
cd frontend
npm install
npm run dev
```

## 📊 系统架构

```
┌────────────────────────────────────────────────────────────┐
│  Frontend (React + TS + AntD 5)                            │
│  聊天界面 / 流式渲染 / 反馈按钮 / 断点续流                   │
└─────────────────────────┬──────────────────────────────────┘
                          │ HTTP（裸文本流式，末尾哨兵携带 token 用量）
                          ▼
┌────────────────────────────────────────────────────────────┐
│  Backend (FastAPI)                                         │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  LangGraph 主 Agent（orchestrator.py）               │  │
│  │  intent（单次 LLM：意图 + 槽位 + 指代消解 + 澄清）    │  │
│  │    → 确定性分支节点：                                │  │
│  │    rag_qa / ingredient_search / recommend /          │  │
│  │    cook_start / cook_control / remember /            │  │
│  │    clarify / chitchat / fallback                     │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  RAG：混合检索（稠密 + BM25）+ Rerank + 父块回填      │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  业务模块：auth(JWT) / cook_chat / memory / feedback  │  │
│  └──────────────────────────────────────────────────────┘  │
│  PostgreSQL（会话 checkpoint + 父块 + 记忆 + 反馈）          │
│  Milvus（子块向量） · DeepSeek LLM · Ollama/DashScope 嵌入  │
└────────────────────────────────────────────────────────────┘
```

## 🏗️ 项目结构

### 后端（backend/）

```
backend/
├── app/
│   ├── main.py                    # FastAPI 入口（lifespan 初始化 DB/RAG/Agent）
│   ├── core/                      # 配置（pydantic-settings）/ 日志 / 异常
│   ├── agents/                    # LangGraph 主 Agent
│   │   ├── orchestrator.py        # StateGraph 编排（意图 → 分支路由）
│   │   ├── intent_router.py       # 意图识别（结构化输出，单次 LLM 调用）
│   │   ├── nodes.py               # 各意图分支节点（检索 → 生成）
│   │   ├── cooking.py             # 做菜模式：菜谱解析 + 步骤推送格式化
│   │   └── schemas.py             # Intent 枚举 / IntentResult / AgentState
│   ├── modules/
│   │   ├── auth/                  # JWT 认证
│   │   ├── cook_chat/             # 聊天（流式 / 断点续流 / 回溯 / 删除 / 会话管理）
│   │   ├── memory/                # 长期记忆（Mem0 风格 add/update/delete 提取）
│   │   ├── feedback/              # 消息反馈（👍/👎，bad case 收集）
│   │   └── recipe/                # 菜谱相关服务
│   ├── rag/
│   │   ├── markdown_loader.py     # HowToCook markdown 解析
│   │   ├── pipeline.py            # 入库管道（父子块分离 → PG + Milvus）
│   │   ├── retriever.py           # 混合检索 + 可配置 Rerank + 父块回填
│   │   └── repository.py          # 父块数据访问
│   ├── infra/database.py          # SQLAlchemy 异步引擎
│   └── common/models.py           # Base
├── dishes/                        # 知识库：375 道菜谱 markdown（HowToCook）
├── scripts/ingest_recipes.py      # 知识库入库脚本
├── eval/
│   ├── run_eval.py                # 意图 / 检索评测
│   ├── export_feedback.py         # 导出用户点踩 bad case
│   └── datasets/*.jsonl           # 评测数据集
└── pyproject.toml                 # 依赖声明（uv）
```

### 前端（frontend/）

```
frontend/
├── src/
│   ├── components/ChatBox.tsx     # 消息流（流式渲染 / 反馈 / 回溯 / 删除）
│   ├── pages/ChatPage.tsx         # 布局 + 会话恢复
│   ├── hooks/useChatStore.ts      # zustand 全局状态（历史以 checkpointer 为准）
│   ├── services/cookAIService.ts  # axios + fetch ReadableStream 流式
│   └── styles/                    # CSS Modules
├── vite.config.ts                 # /api 代理到 127.0.0.1:8002
└── package.json
```

### 部署（deploy/）

```
deploy/
├── docker-compose.yml             # 全套服务编排
├── Caddyfile                      # 反向代理（80/443，自动 HTTPS）
└── postgres/init/                 # 数据库初始化 SQL
```

## 📝 API 概览

全部业务接口需登录（JWT），按用户隔离。

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/cook-chat/message` | 发送消息（非流式） |
| POST | `/api/cook-chat/message/stream` | 发送消息（裸文本流，末尾 `\x00{json}` 哨兵携带 token 用量） |
| POST | `/api/cook-chat/sessions/{id}/stream-resume` | 断点续流（刷新后接续生成） |
| GET | `/api/cook-chat/sessions` | 会话列表 |
| GET | `/api/cook-chat/sessions/{id}/messages` | 历史消息分页（从尾部往前） |
| POST | `/api/cook-chat/sessions/{id}/rollback/stream` | 时光回溯（编辑历史消息分叉重跑） |
| POST | `/api/cook-chat/sessions/{id}/delete-messages` | 按问答对删除消息 |
| GET | `/api/cook-chat/sessions/{id}/pending-interrupt` | 查询待确认中断（人工确认卡片） |
| POST | `/api/cook-chat/message/resume` | 恢复中断（确认/取消记住偏好） |
| GET/POST/DELETE | `/api/memory` | 长期记忆管理 |
| POST | `/api/feedback` | 提交消息反馈（1=👍 / -1=👎 / 0=取消） |
| GET | `/api/feedback?session_id=` | 会话反馈列表（前端回显） |
| GET | `/api/cook-chat/health` | 健康检查（无需登录） |

## 🔄 工作流

### 意图路由

单次 LLM 调用完成意图识别（结构化输出：意图 + 槽位 + 指代消解 + 澄清判断），随后路由到确定性分支节点：

| 意图 | 节点 | 说明 |
|------|------|------|
| recipe_search / step_qa / nutrition_qa | `rag_qa` | 混合检索 → 父块回填完整菜谱 → LLM 生成 |
| ingredient_search | `ingredient_search` | 食材反查能做什么菜 |
| recipe_recommend | `recommend` | 按分类/语义推荐菜品 |
| cook_start | `cook_start` | 解析菜谱步骤，进入分步做菜引导 |
| cook_control | `cook_control` | 做菜模式推进/回退/退出（关键词匹配，不调 LLM） |
| remember | `remember` | interrupt 挂起，前端确认后才写入记忆 |
| clarify | `clarify` | 信息不足反问（每会话最多 1 次，之后降级直接检索） |
| chitchat / fallback | `chitchat` / `fallback` | 闲聊引导回做菜 / 能力说明 |

### 做菜模式（分步引导）

说"我要做红烧肉"进入：推送原料清单 + 第 1 步，之后"下一步/上一步/重复/退出"确定性控制；做菜过程中随时提问（"这步用什么火"）自动带当前菜谱上下文回答。状态存于 checkpoint，刷新/换设备不丢进度。

### 会话状态与记忆

- 会话状态由 PostgreSQL checkpointer 持久化（`thread_id = {user_id}:{session_id}` 用户隔离）
- 流式生成为独立后台任务，与 HTTP 连接解耦：刷新页面经 `stream-resume` 断点续流
- 每轮对话后后台异步提取长期记忆（add/update/delete），生成回答时注入最近 20 条偏好

## 📊 评测

```bash
cd backend
.venv/bin/python eval/run_eval.py                        # 全部（意图 + 检索）
.venv/bin/python eval/run_eval.py intent                 # 只测意图识别
.venv/bin/python eval/run_eval.py retrieval --no-rerank  # 检索对比 rerank 开关
.venv/bin/python eval/export_feedback.py                 # 导出用户点踩的 bad case
```

数据集在 `eval/datasets/*.jsonl`；用户点踩的 bad case 导出后人工审核，可改编进数据集形成迭代闭环。

## 🚨 常见问题

**Q: 启动后报错"无法连接到 Milvus"**

A: 确保 Milvus 已启动：`docker compose logs milvus`。

**Q: 前端无法连接后端**

A: 检查：1) 后端是否运行 `curl http://127.0.0.1:8002/api/health`；2) Vite 代理配置 `vite.config.ts`；3) 是否带了 JWT（先登录）。

**Q: 本地 Docker 里 Caddy HTTPS 握手失败**

A: 正常。Caddy 自动申请证书要求域名解析到本机；本地开发请用 `npm run dev`（5173 端口）访问前端。

**Q: 改了代码容器里没生效**

A: 镜像是构建时打包代码的，需重建：`docker compose up -d --build backend`（或 frontend）。

## 📚 相关文档

- [LangGraph 官方文档](https://langchain-ai.github.io/langgraph/)
- [Milvus 官方文档](https://milvus.io/)
- [DeepSeek API 文档](https://platform.deepseek.com/)
- [FastAPI 文档](https://fastapi.tiangolo.com/)

## 📄 许可证

MIT

---

**最后更新**: 2026-12-03
