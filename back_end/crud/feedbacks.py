"""反馈接口函数"""

from typing import Any

from database.mysql_config import async_session_maker
from fastapi import HTTPException, status
from modles.feedbacks import Feedback
from tools.logger import get_logger

logger = get_logger(__name__, "python")


async def create_feedback(user_id: int, content: str) -> dict[str, Any]:
    """
    提交反馈。
    :param user_id: 反馈人用户ID
    :param content: 反馈内容
    :return: 新反馈的信息
    """
    content = content.strip()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="反馈内容不能为空"
        )
    if len(content) > 1000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="反馈内容不能超过1000字"
        )

    async with async_session_maker() as session:
        feedback = Feedback(user_id=user_id, content=content)
        session.add(feedback)
        await session.commit()
        await session.refresh(feedback)

        logger.info(
            "用户提交反馈 feedback_id=%s user_id=%s",
            feedback.id,
            user_id
        )
        return {
            "code": 200,
            "message": "反馈提交成功",
            "data": {
                "id": feedback.id,
                "user_id": feedback.user_id,
                "content": feedback.content,
                "created_at": (
                    feedback.created_at.isoformat()
                    if feedback.created_at else None
                )
            }
        }
