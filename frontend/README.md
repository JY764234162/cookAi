# CookAI Frontend

## 项目简介

CookAI 前端应用 - 基于 React + TypeScript + Ant Design 的烹饪AI助手

## 快速开始

```bash
# 安装依赖
npm install

# 本地开发（Vite）
npm run dev

# 构建生产版本
npm run build

# 预览
npm run preview

# Lint 检查
npm run lint
```

## 主要功能

- 🍳 菜谱搜索与查询
- 💬 实时聊天对话
- 🧑‍🍳 烹饪建议与技巧
- 📱 响应式设计

## 技术栈

- **框架**: React 18
- **语言**: TypeScript
- **UI框架**: Ant Design 5
- **状态管理**: Zustand
- **路由**: React Router 6
- **HTTP客户端**: Axios
- **打包工具**: Vite

## 项目结构

```
src/
├── components/      # React 组件
├── pages/           # 页面
├── services/        # API 服务
├── hooks/           # 自定义 Hooks
├── styles/          # 样式文件
├── App.tsx          # 主应用
└── main.tsx         # 入口点
```

## 环境变量

需要在 `.env` 或通过 Vite 代理配置后端 API：

```
VITE_API_BASE_URL=http://127.0.0.1:8002
```

## API 配置

后端服务默认运行在 `http://127.0.0.1:8002`，Vite 通过代理转发 `/api` 请求。

## 开发指南

### 添加新组件

1. 在 `src/components` 中创建组件文件
2. 导出组件
3. 在需要的地方导入使用

### 调用 API

使用 `src/services/cookAIService.ts` 中的服务方法：

```typescript
import { cookAIService } from '@/services/cookAIService'

const reply = await cookAIService.sendMessage('怎样做番茄鸡蛋面？')
```
