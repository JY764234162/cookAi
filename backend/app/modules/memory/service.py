"""
长期记忆服务：LLM 自动提取 + 查询 + 管理（全部按 user_id 隔离）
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

EXTRACT_PROMPT = """你是用户饮食偏好提取器。分析下面的对话，提取值得**长期记住**的用户偏好。

## 记忆类别
- taste：口味偏好（如 喜欢微辣、偏清淡、爱甜食）
- dislike：忌口/不吃的东西（如 不吃香菜、海鲜过敏）
- equipment：家里厨具（如 有烤箱、只有电饭煲）
- household：用餐情况（如 一家三口吃、一个人住）
- goal：饮食目标（如 在减脂、控制血糖）
- other：其他长期有效的饮食相关信息

## 规则
1. 只提取**长期有效**的偏好；一次性的需求（"今天想吃面"、"这顿清淡点"）不要记
2. 用户没有透露偏好时返回空列表
3. content 用简短陈述句，不超过 30 字

## 对话
用户：{user_message}
助手：{assistant_reply}"""


class MemoryItem(BaseModel):
    category: str = Field(description="taste/dislike/equipment/household/goal/other")
    content: str = Field(description="简短陈述句，不超过30字")


class MemoryExtraction(BaseModel):
    memories: list[MemoryItem] = Field(default_factory=list)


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
    """从一轮对话中提取偏好并写入（异步后台调用，失败静默）"""
    try:
        result: MemoryExtraction = await _get_extractor().ainvoke(
            EXTRACT_PROMPT.format(
                user_message=user_message,
                assistant_reply=assistant_reply[:500],
            )
        )
        if not result.memories:
            return

        async with AsyncSessionFactory() as session:
            async with session.begin():
                existing = set(
                    (await session.scalars(
                        select(UserMemory.content).where(UserMemory.user_id == user_id)
                    )).all()
                )
                for item in result.memories:
                    content = item.content.strip()[:300]
                    if content and content not in existing:
                        session.add(UserMemory(
                            user_id=user_id,
                            category=item.category[:20],
                            content=content,
                        ))
                        logger.info(f"🧠 新记忆 [{item.category}] {content} (user={user_id})")

    except Exception as e:
        logger.error(f"记忆提取失败: {e}")


async def list_memories(user_id: UUID) -> list[UserMemory]:
    """用户的全部记忆"""
    async with AsyncSessionFactory() as session:
        result = await session.scalars(
            select(UserMemory)
            .where(UserMemory.user_id == user_id)
            .order_by(UserMemory.created_at.desc())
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
    """记忆的 prompt 注入文本；无记忆返回空串"""
    memories = await list_memories(user_id)
    if not memories:
        return ""
    lines = [f"- {m.content}" for m in memories]
    return "用户长期偏好（生成回答时请自动规避忌口、迎合口味）：\n" + "\n".join(lines)
