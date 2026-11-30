-- CookAI PostgreSQL 初始化脚本
-- 创建数据库和用户

-- 创建用户
CREATE USER cookai WITH PASSWORD 'cookai123';

-- 创建数据库
CREATE DATABASE cookai OWNER cookai;

-- 授予权限
GRANT ALL PRIVILEGES ON DATABASE cookai TO cookai;

-- 切换到 cookai 数据库进行后续操作（通过别的会话）
-- \c cookai

COMMENT ON DATABASE cookai IS 'CookAI - 基于RAG的厨房AI助手';
