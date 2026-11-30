#!/bin/bash
# PostgreSQL 初始化脚本：创建 cookai 数据库和用户

set -e

echo "🔧 创建 CookAI 数据库和用户..."

# 连接到 PostgreSQL 默认数据库
psql -U postgres -h 127.0.0.1 << EOF
-- 创建用户
CREATE USER cookai WITH PASSWORD 'cookai123';

-- 创建数据库
CREATE DATABASE cookai OWNER cookai;

-- 授予权限
GRANT ALL PRIVILEGES ON DATABASE cookai TO cookai;

-- 连接到 cookai 数据库
\c cookai

-- 授予 schema 权限
GRANT ALL ON SCHEMA public TO cookai;

-- 授予表权限
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO cookai;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO cookai;

-- 确认
SELECT 'cookai 数据库创建完成！' as status;
EOF

echo "✅ 数据库初始化完成"
