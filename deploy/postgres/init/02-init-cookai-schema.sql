-- CookAI RAG 知识库表初始化
-- 父块存储（完整菜品和技巧内容）

CREATE TABLE IF NOT EXISTS recipe_chunks (
    id UUID PRIMARY KEY,
    recipe_id VARCHAR(300) NOT NULL UNIQUE,
    title VARCHAR(300) NOT NULL,
    category VARCHAR(100) NOT NULL,
    difficulty VARCHAR(50),
    calories VARCHAR(100),
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_recipe_chunks_recipe_id
    ON recipe_chunks(recipe_id);

CREATE INDEX IF NOT EXISTS idx_recipe_chunks_category
    ON recipe_chunks(category);


CREATE TABLE IF NOT EXISTS tip_chunks (
    id UUID PRIMARY KEY,
    tip_id VARCHAR(300) NOT NULL UNIQUE,
    title VARCHAR(300) NOT NULL,
    category VARCHAR(100) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tip_chunks_tip_id
    ON tip_chunks(tip_id);

CREATE INDEX IF NOT EXISTS idx_tip_chunks_category
    ON tip_chunks(category);


-- 表注释
COMMENT ON TABLE recipe_chunks IS '菜品知识块（父块）- 完整菜品内容存储，子块通过 parent_id 关联';
COMMENT ON COLUMN recipe_chunks.id IS '父块主键（UUID）';
COMMENT ON COLUMN recipe_chunks.recipe_id IS '菜品唯一标识（菜名）';
COMMENT ON COLUMN recipe_chunks.title IS '菜品名称';
COMMENT ON COLUMN recipe_chunks.category IS '菜品分类（如 meat_dish, vegetable_dish）';
COMMENT ON COLUMN recipe_chunks.difficulty IS '烹饪难度（如 ★★★）';
COMMENT ON COLUMN recipe_chunks.calories IS '卡路里信息';
COMMENT ON COLUMN recipe_chunks.content IS '完整菜品内容（Markdown）';
COMMENT ON COLUMN recipe_chunks.created_at IS '创建时间';

COMMENT ON TABLE tip_chunks IS '技巧知识块（父块）- 完整技巧内容存储，子块通过 parent_id 关联';
COMMENT ON COLUMN tip_chunks.id IS '父块主键（UUID）';
COMMENT ON COLUMN tip_chunks.tip_id IS '技巧唯一标识（技巧名）';
COMMENT ON COLUMN tip_chunks.title IS '技巧名称';
COMMENT ON COLUMN tip_chunks.category IS '技巧分类';
COMMENT ON COLUMN tip_chunks.content IS '完整技巧内容（Markdown）';
COMMENT ON COLUMN tip_chunks.created_at IS '创建时间';
