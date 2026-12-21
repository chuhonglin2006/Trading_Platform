"""管理员界面反馈"""
from typing import Any

from database.mysql_config import async_session_maker
from modles.feedbacks import Feedback
from modles.user import User
from sqlalchemy import select


async def get_all_feedbacks() -> dict[str, Any]:
    """
    获取所有用户反馈。
    列表接口一次返回全部反馈，后端按提交时间倒序，前端负责搜索和分页。
    通过 LEFT JOIN users 一次性取到反馈人的用户名和邮箱，避免 N+1 查询；
    用户不存在时 username、email 为 None，反馈本身仍会返回。
    """
    async with async_session_maker() as session:
        stmt = (
            select(
                Feedback,
                User.username,
                User.email
            )
            .outerjoin(User, Feedback.user_id == User.id)
            .order_by(
                Feedback.created_at.desc(),
                Feedback.id.desc()
            )
        )

        result = await session.execute(stmt)
        rows = result.all()

        feedbacks = [
            {
                "id": feedback.id,
                "user_id": feedback.user_id,
                "username": username,
                "email": email,
                "content": feedback.content,
                "created_at": (
                    feedback.created_at.isoformat()
                    if feedback.created_at else None
                )
            }
            for feedback, username, email in rows
        ]

        return {
            "code": 200,
            "message": "获取反馈列表成功",
            "data": feedbacks
        }
