# 用户体系 + 长期记忆 实现方案

## 1. 总体架构

```
                    ┌──────────────┐
  登录/注册 ────────→│  users 表     │  JWT（7 天有效）
                    └──────┬───────┘
                           │ user_id
        ┌──────────────────┼──────────────────┐
        ▼                  ▼                  ▼
  chat_sessions       user_memories      checkpoints
  （会话归属隔离）     （长期记忆）        （thread_id 前缀 user_id 隔离）
```

**隔离原则**：一切数据以 `user_id` 为边界。接口从 JWT 解析 user_id，禁止客户端传 user_id。

## 2. 用户管理

### 数据模型
```
users: id(UUID) / username(唯一) / password_hash(bcrypt) / nickname / created_at
```

### 接口
| 接口 | 说明 |
|------|------|
| POST /api/auth/register | 注册（username + password + nickname） |
| POST /api/auth/login | 登录，返回 JWT |
| GET /api/auth/me | 当前用户信息 |

### 鉴权
- JWT（HS256），payload: `{sub: user_id, exp}`
- FastAPI 依赖 `get_current_user`：解析 `Authorization: Bearer <token>`，无效 → 401
- cook-chat 全部接口（发消息/会话 CRUD）挂此依赖
- `chat_sessions` 增加 `user_id` 列，查询/删除均按 user_id 过滤
- checkpointer 的 thread_id 使用 `{user_id}:{session_id}` 复合形式，天然隔离

### 前端
- `/login` 登录注册页；token 存 localStorage（`cookai_token`）
- axios 请求拦截器自动带 token；响应 401 → 清 token 跳登录页
- 路由守卫：无 token 访问 `/` → 重定向 `/login`
- fetch 流式请求同样带 Authorization 头

## 3. 长期记忆

### 数据模型（显式偏好，结构化）
```
user_memories: id(UUID) / user_id / category / content / created_at / updated_at
category: taste(口味) / dislike(忌口) / equipment(厨具) / household(用餐人数) / goal(饮食目标) / other
```

选结构化表而非向量记忆的原因：偏好是**少量、高价值、需精确生效**的数据（"不吃香菜"必须在每轮生效），
全量注入 prompt 即可，不需要相似度检索；用户可查看/编辑，可解释性强。

### 写入路径（自动提取）
每轮对话完成后**异步**提取（不阻塞响应）：
```
对话(user+assistant) → LLM 提取 prompt → [{category, content}] 或 []
→ 与现有记忆去重（同 user_id + category + content 跳过）→ 写入
```
提取 prompt 只关注长期偏好（忌口/口味/厨具/人数/目标），忽略一次性信息（"今天想吃面"不记）。

### 读取路径（生成注入）
```
rag_qa / recommend / ingredient_search 节点
→ 从 state.user_id 查 user_memories
→ 拼入 system prompt：「用户偏好：不吃香菜；喜欢微辣；家里有烤箱」
→ 生成时自动规避/迎合
```

### 记忆管理接口（用户可见可控）
| 接口 | 说明 |
|------|------|
| GET /api/memory | 我的记忆列表 |
| POST /api/memory | 手动添加 |
| DELETE /api/memory/{id} | 删除（校验归属） |

前端：侧边栏底部「我的偏好」入口，Modal 列表 + 删除 + 手动添加。

## 4. 实施步骤
1. 后端：users 表 + JWT + auth 接口
2. 后端：chat_sessions 加 user_id、checkpointer thread 加前缀、接口鉴权
3. 前端：登录页 + token 拦截 + 路由守卫
4. 后端：user_memories 表 + 异步提取 + prompt 注入 + 记忆接口
5. 前端：偏好管理 Modal

## 5. 数据迁移
开发期直接执行：
```sql
ALTER TABLE chat_sessions ADD COLUMN user_id VARCHAR(36);
-- 旧匿名会话直接删除（或保留为 NULL 不展示）
DELETE FROM chat_sessions WHERE user_id IS NULL;
```
