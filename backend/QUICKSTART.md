# 🚀 CookAI Tips 入库快速启动

## 📋 前置要求

✅ PostgreSQL 已启动（默认 localhost:5432）  
✅ Milvus 已启动（默认 localhost:19530）  
✅ Python 依赖已安装（`uv sync`）

---

## 1️⃣ 创建数据库和用户

**方式 A：使用 SQL 脚本（推荐）**
```bash
bash scripts/init_db.sh
```

**方式 B：手动创建**
```sql
psql -U postgres -h 127.0.0.1

CREATE USER cookai WITH PASSWORD 'cookai123';
CREATE DATABASE cookai OWNER cookai;
GRANT ALL PRIVILEGES ON DATABASE cookai TO cookai;
```

---

## 2️⃣ 初始化数据库表

```bash
.venv/bin/python scripts/init_database.py
```

**预期输出：**
```
✅ 数据库连接成功
✅ 数据库表创建成功
   - recipe_chunks
   - tip_chunks
```

---

## 3️⃣ 运行 Tips 入库测试

```bash
.venv/bin/python scripts/test_ingest_tips.py
```

**流程：**
1. 检查环境（依赖、Milvus、PostgreSQL）
2. 加载 HowToCook/tips 下的 markdown 文件
3. 分离父块 → PostgreSQL
4. 分离子块 → Milvus（混合检索）
5. 验证检索效果

**预期输出：**
```
✅ 加载成功
   父块数（完整技巧）：~19
   子块数（切分片段）：~200-300

✅ Milvus 入库成功
✅ PostgreSQL 入库成功

✅ Tips 入库测试完成！
   Collection: cooking_tips_test
   子块总数: 245
   嵌入模型: dashscope
   检索模式: 混合（稠密 + 稀疏向量）
```

---

## 🔧 故障排查

### PostgreSQL 连接失败
```bash
# 检查 PostgreSQL 状态
brew services list

# 启动 PostgreSQL
brew services start postgresql@15
```

### Milvus 连接失败
```bash
# 检查 Milvus 状态
docker ps | grep milvus

# 启动 Milvus
docker compose -f ../deploy/docker-compose.yml up -d milvus
```

### Python 依赖问题
```bash
# 重新同步依赖
uv sync

# 使用虚拟环境的 Python
.venv/bin/python -m pip list
```

---

## 📊 完整流程

```bash
# 1. 创建数据库
bash scripts/init_db.sh

# 2. 初始化表
.venv/bin/python scripts/init_database.py

# 3. 入库测试
.venv/bin/python scripts/test_ingest_tips.py

# ✅ 完成！
```

---

## 🎯 下一步

✅ **Tips 入库通过** → 全量入库菜品
```bash
.venv/bin/python scripts/ingest_recipes.py
```

✅ **启动后端服务**
```bash
.venv/bin/python -m uvicorn app.main:app --reload --port 8002
```

✅ **启动前端应用**
```bash
cd ../frontend
npm run dev
```
