# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概览

CookAI：基于 RAG 的厨房 AI 助手。FastAPI + LangGraph 后端，React + TypeScript + Ant Design 5 前端，知识库来自 HowToCook 的 375 道菜谱 markdown（`backend/dishes/`）。

## 常用命令

```bash
# 依赖服务（PostgreSQL 16 / Milvus 3.0 / etcd / MinIO / Attu）
cd deploy && docker compose up -d

# 后端（backend/ 目录，Python 3.14+，uv 管理依赖，端口 8002）
cd backend
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8002
uv add <package>                      # 加依赖（pyproject.toml + uv.lock）

# 前端（frontend/ 目录，npm，端口 5173，/api 代理到 127.0.0.1:8002）
cd frontend
npm run dev
npm run build                         # tsc + vite build
npx tsc --noEmit                      # 类型检查

# 知识库入库（读取 backend/dishes/*.md → 父块存 PG、子块向量存 Milvus）
cd backend && .venv/bin/python scripts/ingest_recipes.py

# 评测（意图识别准确率 + 检索命中率，数据集在 backend/eval/datasets/*.jsonl）
cd backend
.venv/bin/python eval/run_eval.py                        # 全部
.venv/bin/python eval/run_eval.py intent                 # 只测意图
.venv/bin/python eval/run_eval.py retrieval --no-rerank  # 检索对比 rerank 开关
.venv/bin/python eval/export_feedback.py                 # 导出用户点踩的 bad case（人工审核后改编进数据集）
```

## 架构

### 后端分层（backend/app/）

- `modules/`：业务模块（`auth` JWT 认证、`cook_chat` 聊天、`memory` 长期记忆、`feedback` 消息反馈、`recipe`），每个模块 router/service/models 三件套
- `agents/`：LangGraph 主 Agent
- `rag/`：检索与入库管线
- `core/`：配置（pydantic-settings，全部走 `.env`）、日志
- `infra/`：数据库连接

### Agent 图（agents/orchestrator.py）

单次 LLM 调用完成意图识别（`intent_router.py`，结构化输出：意图 + 槽位 + 指代消解 + 澄清判断），然后按意图路由到确定性分支节点（`nodes.py`）：`rag_qa` / `ingredient_search` / `recommend` / `cook_start` / `cook_control` / `remember` / `clarify` / `chitchat` / `fallback`。澄清最多 1 次，之后降级为直接检索。`remember` 节点用 `interrupt()` 挂起等待人工确认（前端确认卡片）。

### 做菜模式（分步引导）

`cook_start` 取父块解析原料清单 + 步骤列表（`agents/cooking.py`，HowToCook 章节结构统一：`## 必备原料和工具` / `## 操作`），存入 state 的 `cooking` 字段（recipe/steps/index）；`cook_control` 确定性推进/回退/退出（关键词匹配，不调 LLM），非控制指令降级为 `rag_qa`。意图识别时 `cooking` 状态注入 prompt，用于区分流程指令与做菜中提问。

### 会话状态与流式（modules/cook_chat/service.py）

- 会话状态由 **PostgreSQL checkpointer**（AsyncPostgresSaver）持久化；`thread_id = "{user_id}:{session_id}"` 实现用户隔离
- 流式生成是**独立后台任务**（与 HTTP 连接解耦），`_ActiveStream` 广播注册表支持多订阅者：刷新页面后经 `stream-resume` 接口断点续流（先补发 buffer 存量再实时接续）
- 流的 wire 协议是**裸文本流**（不是 SSE），流末尾追加 `\x00{json}` 哨兵携带 token 用量，前端 `makeStreamParser` 分离
- 消息删除：同 id 替换为 `__deletion__` 标记消息（content 为删除条数），其余 RemoveMessage
- 时光回溯：`aget_state_history` 找到目标 checkpoint，传旧 config 分叉重跑
- 历史消息分页：从尾部 `limit`/`before`，返回全局起始索引（前端 rollback 定位依赖它）

### RAG（rag/retriever.py）

父子块结构：父块（完整菜谱）存 PostgreSQL，子块向量存 Milvus（`cooking_knowledge` collection）。混合检索 = 稠密向量（Ollama `qwen3-embedding:0.6b`）+ BM25 稀疏，子块命中后父块回填完整菜谱。Rerank 按 `RERANK_PROVIDER` 切换：`milvus`（服务端下推）/ `ollama`（Qwen3-Reranker 生成式打分，取 yes token 的 logprob 概率作为连续分数）/ `none`。检索调试日志独立写入 `backend/logs/rag.log`。

### 长期记忆（modules/memory/）

Mem0 风格管理式提取：每轮对话后后台 LLM 调用输出 add/update/delete 操作集合，存 `user_memories` 表（按用户隔离），生成回答时注入最近 20 条（新的在后，冲突以新为准）。

### 前端（frontend/src/）

- `pages/ChatPage.tsx`：布局 + 首次会话恢复（ref 守卫防 StrictMode 双执行）
- `hooks/useChatStore.ts`：zustand 全局状态；消息历史以 checkpointer 为准，分页加载（每页 10 条）
- `components/ChatBox.tsx`：消息流。流式渲染用 buffer + requestAnimationFrame 节流（每帧最多渲染一次）；滚动逻辑：跟随吸底 / 用户上滚解除 / 向上分页位置保持（`overflow-anchor: none` 禁用原生锚定，手动补偿避免双重叠加）
- `services/cookAIService.ts`：axios（JWT 拦截器）+ fetch ReadableStream 流式；会话 ID 优先级 URL `?session_id=` > localStorage > 新生成

## 关键约定

- **`.env` 含真实 API key，绝不 commit**；配置项定义在 `app/core/config.py`
- 数据库表结构以 `deploy/postgres/init/` 初始化 SQL 为准（Docker 仅在空数据卷时执行）；新增列需手动 `ALTER TABLE`
- Ollama 跑在局域网另一台主机（`OLLAMA_BASE_URL`），注意新版 Ollama 按 GGUF 元数据校验模型能力（带 pooling 的 reranker 转换版会被拒绝 chat/generate 端点）
- 意图分类等内部 LLM 调用带 `nostream` tag，不会流给前端；改动节点时注意保留
- checkpointer 中持久化的 `AIMessage` 必须直接来自模型响应（含 `usage_metadata`），不要重建消息对象，否则 token 用量丢失
