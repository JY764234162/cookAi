#!/bin/bash
# 完整测试流程脚本

set -e  # 任何命令失败则退出

cd "$(dirname "$0")/../"

echo "🚀 CookAI Tips 入库测试"
echo "======================================"

# 1. 检查依赖
echo "✅ 检查环境..."
python -c "import langchain; print(f'   LangChain: OK')"
python -c "import pymilvus; print(f'   PyMilvus: OK')"
python -c "import sqlalchemy; print(f'   SQLAlchemy: OK')"

# 2. 检查 HowToCook 数据
TIPS_DIR="../HowToCook/tips"
if [ ! -d "$TIPS_DIR" ]; then
    echo "❌ 错误：找不到 $TIPS_DIR"
    exit 1
fi
TIPS_COUNT=$(find "$TIPS_DIR" -name "*.md" | wc -l)
echo "✅ 找到 $TIPS_COUNT 个技巧文件"

# 3. 检查 Milvus
echo ""
echo "🔍 检查 Milvus 连接..."
python << 'EOF'
from pymilvus import MilvusClient
from app.core.config import settings

try:
    client = MilvusClient(url=settings.rag.milvus_url)
    print(f"✅ Milvus 连接成功: {settings.rag.milvus_url}")
except Exception as e:
    print(f"❌ Milvus 连接失败: {e}")
    exit(1)
EOF

# 4. 检查 PostgreSQL
echo ""
echo "🔍 检查 PostgreSQL 连接..."
python << 'EOF'
import asyncio
from sqlalchemy import text
from app.infra.database import AsyncSessionFactory

async def check_db():
    try:
        async with AsyncSessionFactory() as session:
            result = await session.execute(text("SELECT 1"))
            print(f"✅ PostgreSQL 连接成功")
    except Exception as e:
        print(f"❌ PostgreSQL 连接失败: {e}")
        exit(1)

asyncio.run(check_db())
EOF

# 5. 执行入库
echo ""
echo "📥 开始入库 Tips..."
python scripts/ingest_tips_only.py

echo ""
echo "✅ 测试完成！"
echo "======================================"
