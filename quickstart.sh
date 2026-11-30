#!/bin/bash
# CookAI 快速启动脚本

set -e

# 颜色定义
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║   CookAI - 烹饪AI助手快速启动脚本    ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

# 检查依赖
check_dependencies() {
    echo -e "${YELLOW}📋 检查依赖...${NC}"

    # 检查 Python
    if ! command -v python3 &> /dev/null; then
        echo -e "${RED}✗ Python 3 未安装${NC}"
        exit 1
    fi
    echo -e "${GREEN}✓ Python 3${NC}"

    # 检查 Node.js
    if ! command -v node &> /dev/null; then
        echo -e "${RED}✗ Node.js 未安装${NC}"
        exit 1
    fi
    echo -e "${GREEN}✓ Node.js${NC}"

    # 检查 Docker (可选)
    if command -v docker &> /dev/null; then
        echo -e "${GREEN}✓ Docker${NC}"
    else
        echo -e "${YELLOW}⚠ Docker 未安装（可选，需要手动启动数据库）${NC}"
    fi

    echo ""
}

# 启动后端
start_backend() {
    echo -e "${YELLOW}🚀 启动后端服务...${NC}"

    cd cookAI/backend

    # 检查虚拟环境
    if [ ! -d ".venv" ]; then
        echo -e "${YELLOW}  创建虚拟环境...${NC}"
        uv sync
    fi

    # 激活虚拟环境
    source .venv/bin/activate

    # 检查 .env
    if [ ! -f ".env" ]; then
        echo -e "${YELLOW}  复制 .env 模板...${NC}"
        cp .env.example .env
        echo -e "${RED}  ⚠ 请编辑 .env 文件，填入 DeepSeek API Key${NC}"
        read -p "按 Enter 继续..."
    fi

    echo -e "${GREEN}✓ 后端准备就绪${NC}"
    echo -e "${YELLOW}  启动命令: python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8002${NC}"
    echo ""

    cd ../..
}

# 启动前端
start_frontend() {
    echo -e "${YELLOW}🎨 启动前端应用...${NC}"

    cd cookAI/frontend

    # 检查依赖
    if [ ! -d "node_modules" ]; then
        echo -e "${YELLOW}  安装依赖...${NC}"
        npm install
    fi

    echo -e "${GREEN}✓ 前端准备就绪${NC}"
    echo -e "${YELLOW}  启动命令: npm run dev${NC}"
    echo ""

    cd ../..
}

# 启动数据库服务
start_databases() {
    echo -e "${YELLOW}🗄️  启动数据库服务...${NC}"

    if command -v docker &> /dev/null; then
        echo -e "${YELLOW}  使用 Docker Compose 启动服务...${NC}"
        docker compose up -d
        echo -e "${GREEN}✓ 数据库服务已启动${NC}"
    else
        echo -e "${RED}  ✗ 请手动启动以下服务:${NC}"
        echo -e "${YELLOW}    - PostgreSQL (port 5432)${NC}"
        echo -e "${YELLOW}    - Milvus (port 19530)${NC}"
        echo -e "${YELLOW}    - Ollama (port 11434)${NC}"
    fi
    echo ""
}

# 主菜单
show_menu() {
    echo -e "${BLUE}请选择操作:${NC}"
    echo "1. 完整启动（数据库 + 后端 + 前端）"
    echo "2. 仅启动后端"
    echo "3. 仅启动前端"
    echo "4. 启动数据库服务"
    echo "5. 构建知识库"
    echo "6. 退出"
    echo ""
}

# 构建知识库
build_knowledge_base() {
    echo -e "${YELLOW}📚 构建知识库...${NC}"

    cd cookAI/backend
    source .venv/bin/activate

    echo -e "${YELLOW}  执行数据入库脚本...${NC}"
    python scripts/ingest_recipes.py

    echo -e "${GREEN}✓ 知识库构建完成${NC}"
    echo ""

    cd ../..
}

# 主程序
main() {
    check_dependencies

    while true; do
        show_menu
        read -p "请输入选项 (1-6): " choice

        case $choice in
            1)
                echo -e "${BLUE}启动所有服务...${NC}"
                start_databases
                start_backend
                start_frontend
                echo -e "${GREEN}所有服务已准备就绪！${NC}"
                echo -e "${YELLOW}📌 下一步操作:${NC}"
                echo "   1. 在新终端中进入 cookAI/backend，运行:"
                echo "      source .venv/bin/activate"
                echo "      python -m uvicorn app.main:app --reload --port 8002"
                echo "   2. 在另一个新终端中进入 cookAI/frontend，运行:"
                echo "      npm run dev"
                echo "   3. 访问 http://127.0.0.1:5173 开始使用"
                ;;
            2)
                start_backend
                echo -e "${YELLOW}📌 启动后端的命令:${NC}"
                echo "   cd cookAI/backend"
                echo "   source .venv/bin/activate"
                echo "   python -m uvicorn app.main:app --reload --port 8002"
                ;;
            3)
                start_frontend
                echo -e "${YELLOW}📌 启动前端的命令:${NC}"
                echo "   cd cookAI/frontend"
                echo "   npm run dev"
                ;;
            4)
                start_databases
                ;;
            5)
                build_knowledge_base
                ;;
            6)
                echo -e "${GREEN}退出。再见！👋${NC}"
                exit 0
                ;;
            *)
                echo -e "${RED}无效选项，请重试${NC}"
                ;;
        esac

        echo ""
        read -p "按 Enter 继续..."
        clear
    done
}

main
