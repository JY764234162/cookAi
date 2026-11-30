# 🚀 从这里开始

欢迎使用 **CookAI** - 基于RAG的烹饪AI助手！

## 📂 你在这里

```
gitproject/
├── HowToCook/           # 原始数据（菜品 + 技巧）
├── cookAI/              # ⭐ 你的完整项目（后端 + 前端）
├── START_HERE.md        # 👈 你在这里
├── README.md            # 总体说明
├── PROJECT_COMPLETION_REPORT.md  # 完成报告
├── IMPLEMENTATION_SUMMARY.md     # 实现细节
├── CHECKLIST.md         # 检查清单
└── quickstart.sh        # 快速启动脚本
```

## ⚡ 3 秒快速开始

```bash
# 一键启动
bash quickstart.sh
```

选择选项 1，然后按提示操作。

## 📋 10 分钟完整启动

### 1️⃣ 准备环境 (2 分钟)

```bash
# 检查系统依赖
python3 --version  # >= 3.14
node --version     # >= 18
docker --version   # 推荐有

# 启动数据库服务
docker compose up -d

# 拉取 Ollama 嵌入模型
ollama pull qwen2.5-embedding:0.6b
```

### 2️⃣ 启动后端 (5 分钟)

```bash
cd cookAI/backend

# 安装依赖
uv sync

# 激活虚拟环境
source .venv/bin/activate

# 配置环境变量
cp .env.example .env
# 👉 编辑 .env，填入 DEEPSEEK_API_KEY

# 构建知识库（入库菜谱）
python scripts/ingest_recipes.py

# 启动服务
python -m uvicorn app.main:app --reload --port 8002
```

✅ 后端运行在 http://127.0.0.1:8002  
📚 API 文档: http://127.0.0.1:8002/docs

### 3️⃣ 启动前端 (3 分钟)

在新终端中：

```bash
cd cookAI/frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev
```

✅ 前端运行在 http://127.0.0.1:5173  
🌐 访问这个地址开始使用

## 🎯 核心功能

- 🍳 **菜谱搜索** - "怎样做番茄鸡蛋面？"
- 🧑‍🍳 **烹饪建议** - "怎样快速做晚餐？"
- 📝 **食材搜索** - "我有豆腐和鸡蛋，能做什么？"
- 💡 **烹饪技巧** - "怎样判断油温？"

## 📚 文档导航

| 文档 | 适合场景 |
|------|---------|
| [README.md](./README.md) | 了解整个项目 |
| [cookAI/README.md](./cookAI/README.md) | 快速启动 |
| [cookAI/backend/README.md](./cookAI/backend/README.md) | 后端开发 |
| [cookAI/frontend/README.md](./cookAI/frontend/README.md) | 前端开发 |
| [CHECKLIST.md](./CHECKLIST.md) | 完整验证清单 |
| [PROJECT_COMPLETION_REPORT.md](./PROJECT_COMPLETION_REPORT.md) | 项目总结 |

## 🐛 常见问题

**Q: 后端启动报错 "ModuleNotFoundError"**

A: 检查虚拟环境：`which python` 应该显示 `.venv` 路径

```bash
uv sync --refresh
```

**Q: 前端无法连接后端**

A: 检查后端运行：`curl http://127.0.0.1:8002/`

**Q: 知识库入库失败**

A: 检查 Milvus 运行：`telnet 127.0.0.1 19530`

更多问题？查看 [CHECKLIST.md](./CHECKLIST.md) 的故障排除部分。

## 🏗️ 项目结构

```
cookAI/
├── backend/        # FastAPI + LangGraph + RAG
│   └── app/
│       ├── agents/     # LangGraph 工作流
│       ├── rag/        # 向量库 + 检索
│       └── modules/    # API 路由
│
└── frontend/       # React + TypeScript
    └── src/
        ├── components/  # UI 组件
        ├── pages/       # 页面
        └── services/    # API 调用
```

## 💡 核心概念

**意图识别** → 识别用户想要什么  
**工具调用** → 调用合适的工具查询数据  
**RAG 检索** → 从知识库中找到相关菜谱  
**LLM 生成** → 生成自然的回复  

## 🔄 数据流

```
用户输入
   ↓
意图识别 (IntentRouter)
   ↓
工具调用 (CookingAdvisor)
   ↓
RAG 检索 (Milvus)
   ↓
LLM 生成 (DeepSeek)
   ↓
前端显示
```

## 🎓 技术栈

**后端**:
- FastAPI (Web 框架)
- LangGraph (工作流编排)
- Milvus (向量数据库)
- PostgreSQL (关系数据库)
- DeepSeek LLM

**前端**:
- React 18 (UI 框架)
- TypeScript (编程语言)
- Ant Design 5 (UI 组件库)
- Vite (打包工具)

## 📊 数据规模

- **菜品**: 375 道
- **技巧**: 19 篇
- **总文档**: 2000+

## ✅ 项目特色

✨ **完整的 RAG 实现** - 从数据加载到终端应用的完整链路  
✨ **智能意图识别** - 规则 + LLM 两层策略  
✨ **生产级代码** - 完整的类型定义、异常处理、日志系统  
✨ **现代化 UI** - Ant Design 5、响应式设计  
✨ **详尽文档** - 多层次说明、快速启动、检查清单  

## 🚀 下一步

1. **立即启动**: `bash quickstart.sh`
2. **查看文档**: 打开 [README.md](./README.md)
3. **尝试功能**: 在聊天框输入菜谱相关问题
4. **扩展功能**: 参考 [后端文档](./cookAI/backend/README.md) 添加新工具

## 📞 获取帮助

- 遇到错误？查看 [CHECKLIST.md](./CHECKLIST.md)
- 想理解架构？查看 [PROJECT_COMPLETION_REPORT.md](./PROJECT_COMPLETION_REPORT.md)
- 想修改代码？查看对应的 README 文件

## 🎉 祝你使用愉快！

```
   🍳 CookAI 烹饪AI助手
   
   让做菜变得更简单
   
   Happy Cooking! 👨‍🍳
```

---

**下一步**: 运行 `bash quickstart.sh` 开始！

