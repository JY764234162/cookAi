# CookAI 意图识别主 Agent 实现计划书

## 1. 现状评估

### 可复用（不动）
| 模块 | 说明 |
|------|------|
| `app/rag/retriever.py` | `CookingRetriever`：混合检索（dense+BM25 sparse）+ DashScope Rerank + PG 父块回填，能力完整 |
| `app/core/config.py` | LLM 配置（deepseek，与 hm-insurance 一致） |
| 依赖 | langgraph、langgraph-checkpoint-postgres 已安装 |

### 需重写（现有骨架的问题）
| 文件 | 问题 |
|------|------|
| `intent_router.py` | 规则误报高（含"做"字就判为查菜谱）；LLM 自由文本分类不可靠；无槽位提取、无指代消解、无澄清 |
| `orchestrator.py` | 所有意图扔给一个自由 tools-Agent，无确定性分支；dataclass state 与 LangGraph reducer 语义不兼容 |
| `cooking_advisor.py` / `tools.py` | 自由 Agent 自选工具，行为不可控、不可观测 → 删除，由确定性分支节点替代 |

## 2. 目标架构

```
user message (+ 对话历史)
        │
        ▼
   intent 节点 ── 一次 LLM 调用（structured output）完成：
        │        意图分类 + 槽位提取 + 指代消解(resolved_query) + 澄清判断
        ▼
  ┌─────┴──────────────────────────────────────┐
  │ recipe_search / step_qa / nutrition_qa     │→ rag_qa 节点：
  │                                            │   混合检索子块 → parent_id 回 PG
  │                                            │   取完整菜谱 → LLM 基于全文生成
  ├────────────────────────────────────────────┤
  │ ingredient_search（食材反查）               │→ 食材检索 → 候选菜品列表 → LLM 组织
  ├────────────────────────────────────────────┤
  │ recipe_recommend（推荐）                    │→ 分类/语义检索 → 候选列表 → LLM 推荐
  ├────────────────────────────────────────────┤
  │ clarify（需澄清）                           │→ 生成反问（每会话最多 1 次，超出转 rag_qa）
  ├────────────────────────────────────────────┤
  │ chitchat（闲聊）                            │→ LLM 简短回复，引导回做菜话题
  ├────────────────────────────────────────────┤
  │ fallback（兜底）                            │→ 能力说明 + 示例问法
  └────────────────────────────────────────────┘
```

### 意图枚举与槽位
| 意图 | 说明 | 槽位 |
|------|------|------|
| `recipe_search` | 查菜谱/怎么做某道菜 | dish_name |
| `step_qa` | 针对某菜的步骤/细节追问 | dish_name |
| `nutrition_qa` | 热量/营养属性 | dish_name |
| `ingredient_search` | 有食材能做什么 | ingredients[] |
| `recipe_recommend` | 推荐（分类/场景） | category |
| `clarify` | 查询过模糊，需反问 | - |
| `chitchat` | 闲聊寒暄 | - |
| `fallback` | 无法识别 | - |

### 兜底分级
```
LLM 判断信息不足 → clarify（反问，会话内最多 1 次，仍模糊则按最接近的检索回答）
检索结果为空     → fallback（说明能力范围 + 示例问法）
```

## 3. 实施阶段

### Phase 1（本次）：最小闭环 ✅ 目标：终端多轮对话可用
1. `app/agents/schemas.py` — 意图枚举、`IntentResult`（结构化输出）、`AgentState`
2. `app/agents/intent_router.py` — LLM structured output 分类器（含指代消解）
3. `app/agents/nodes.py` — 各分支节点（rag_qa / ingredient / recommend / clarify / chitchat / fallback）
4. `app/agents/orchestrator.py` — StateGraph 组装
5. 删除 `cooking_advisor.py`、`tools.py`
6. `scripts/chat_demo.py` — 交互式多轮对话 demo

### Phase 2：效果调优
- 推荐意图的场景标签（下饭菜/快手菜需要元数据打标）
- tips 知识库入库（技巧类问题目前无数据源）
- 检索分数阈值兜底

### Phase 3：服务化
- 接入 FastAPI（`app/modules/cook_chat/` 已有骨架）
- postgres checkpointer 会话持久化

## 4. 已知配置问题（顺手修复）
- `.env` 的 `MILVUS_COLLECTION_NAME=cooking_knowledge1` 与实际入库的 `cooking_knowledge` 不一致，需统一

## 5. 验证方式
- `scripts/chat_demo.py` 交互测试用例：
  1. "红烧肉怎么做" → rag_qa，返回完整菜谱
  2. "那需要多少油？" → 指代消解 → rag_qa（承接上一道菜）
  3. "我有鸡蛋和西红柿" → ingredient_search
  4. "推荐几个素菜" → recommend
  5. "我想做个菜" → clarify 反问
  6. "你好" → chitchat
  7. "今天天气怎么样" → fallback/chitchat
