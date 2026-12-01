"""
长期记忆服务：记忆管理式提取（add/update/delete）+ 查询 + 注入（全部按 user_id 隔离）
"""
from uuid import UUID

from langchain.chat_models import init_chat_model
from pydantic import BaseModel, Field
from sqlalchemy import select, delete

from app.core.config import settings
from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.modules.memory.models import UserMemory

logger = get_logger(__name__)

# 注入 prompt 的记忆上限（按最近更新取）
PREFERENCES_LIMIT = 20

EXTRACT_PROMPT = """你是用户饮食偏好记忆管理器。根据用户最新消息，决定需要执行的记忆操作。

## 现有记忆
{existing}

## 记忆类别
- taste：口味偏好（如 喜欢微辣、偏清淡）
- dislike：忌口/不吃的东西（如 不吃香菜、海鲜过敏）
- equipment：家里厨具（如 有烤箱、只有电饭煲）
- household：用餐情况（如 一家三口吃、一个人住）
- goal：饮食目标（如 在减脂、控制血糖）
- other：其他长期有效的饮食相关信息

## 操作类型
- add：用户表达了现有记忆中没有的长期偏好
- update：用户的话修正了某条现有记忆（填 target_index 为现有记忆编号）
- delete：用户明确推翻了某条现有记忆（如"我现在吃香菜了"，填 target_index）
- 无需任何操作：一次性需求（"今天想吃面"）、闲聊、没有新偏好信息

## 规则
1. 只从【用户消息】提取；【助手回复】仅作上下文参考，助手说的内容不是用户偏好
2. 必须是用户明确表达、长期有效的偏好；大多数轮次应该没有任何操作，宁缺毋滥
3. content 用简短陈述句，不超过 30 字
4. 与现有记忆语义重复的内容不要 add

## 对话
【用户消息】{user_message}
【助手回复·仅供参考】{assistant_reply}"""


class MemoryOperation(BaseModel):
    action: str = Field(description="add / update / delete")
    target_index: int | None = Field(default=None, description="update/delete 时的现有记忆编号")
    category: str = Field(default="other", description="taste/dislike/equipment/household/goal/other")
    content: str = Field(default="", description="add/update 时的偏好内容，简短陈述句")


class MemoryExtraction(BaseModel):
    operations: list[MemoryOperation] = Field(default_factory=list)


_extractor = None


def _get_extractor():
    global _extractor
    if _extractor is None:
        model = init_chat_model(
            settings.llm.chat_model,
            api_key=settings.llm.api_key,
            extra_body={"thinking": {"type": "disabled"}},
        )
        _extractor = model.with_structured_output(MemoryExtraction).with_config({
            "tags": ["nostream"]
        })
    return _extractor


async def extract_and_save(user_id: UUID, user_message: str, assistant_reply: str) -> None:
    """从一轮对话中提取记忆操作并执行（异步后台调用，失败静默）"""
    try:
        # 现有记忆（带编号）一起给 LLM，由它决定 add/update/delete
        existing = await list_memories(user_id)
        if existing:
            existing_text = "\n".join(
                f"[{i}] ({m.category}) {m.content}" for i, m in enumerate(existing, 1)
            )
        else:
            existing_text = "（暂无）"

        result: MemoryExtraction = await _get_extractor().ainvoke(
            EXTRACT_PROMPT.format(
                existing=existing_text,
                user_message=user_message,
                assistant_reply=assistant_reply[:500],
            )
        )
        if not result.operations:
            return

        async with AsyncSessionFactory() as session:
            async with session.begin():
                existing_contents = {
                    m.content for m in
                    (await session.scalars(
                        select(UserMemory).where(UserMemory.user_id == user_id)
                    )).all()
                }

                for op in result.operations:
                    if op.action == "add":
                        content = op.content.strip()[:300]
                        if content and content not in existing_contents:
                            session.add(UserMemory(
                                user_id=user_id,
                                category=op.category[:20],
                                content=content,
                            ))
                            logger.info(f"🧠 新增记忆 [{op.category}] {content}")

                    elif op.action in ("update", "delete") and op.target_index:
                        # 编号 → 记忆（与 prompt 中的列表一致，updated_at 倒序）
                        idx = op.target_index - 1
                        if not (0 <= idx < len(existing)):
                            continue
                        target = existing[idx]

                        if op.action == "update":
                            content = op.content.strip()[:300]
                            if content:
                                obj = await session.get(UserMemory, target.id)
                                if obj:
                                    obj.category = op.category[:20]
                                    obj.content = content
                                    logger.info(f"🧠 更新记忆 #{op.target_index} → {content}")
                        else:
                            await session.execute(
                                delete(UserMemory).where(UserMemory.id == target.id)
                            )
                            logger.info(f"🧠 删除记忆 #{op.target_index}（{target.content}）")

    except Exception as e:
        logger.error(f"记忆提取失败: {e}")


async def list_memories(user_id: UUID) -> list[UserMemory]:
    """用户的全部记忆（按最近更新排序）"""
    async with AsyncSessionFactory() as session:
        result = await session.scalars(
            select(UserMemory)
            .where(UserMemory.user_id == user_id)
            .order_by(UserMemory.updated_at.desc())
        )
        return list(result.all())


async def add_memory(user_id: UUID, category: str, content: str) -> UserMemory:
    """手动添加记忆"""
    async with AsyncSessionFactory() as session:
        async with session.begin():
            memory = UserMemory(user_id=user_id, category=category[:20], content=content[:300])
            session.add(memory)
            await session.flush()
            return memory


async def delete_memory(user_id: UUID, memory_id: UUID) -> bool:
    """删除记忆（校验归属）"""
    async with AsyncSessionFactory() as session:
        async with session.begin():
            result = await session.execute(
                delete(UserMemory).where(
                    UserMemory.id == memory_id,
                    UserMemory.user_id == user_id,
                )
            )
            return result.rowcount > 0


async def get_preferences_text(user_id: UUID) -> str:
    """记忆的 prompt 注入文本：按最近更新取上限条数，冲突时以最新为准"""
    memories = await list_memories(user_id)  # updated_at 倒序
    if not memories:
        return ""

    # 旧→新排列展示，最新偏好在列表末尾
    memories = list(reversed(memories[:PREFERENCES_LIMIT]))
    lines = [f"- {m.content}" for m in memories]
    return (
        "用户长期偏好（生成回答时请自动规避忌口、迎合口味；如有相互冲突，以列表中靠后的最新偏好为准）：\n"
        + "\n".join(lines)
    )
