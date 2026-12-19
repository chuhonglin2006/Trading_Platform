"""反馈接口"""

from typing import Any

from crud.feedbacks import create_feedback
from crud.users import get_user_info
from fastapi import APIRouter, Depends
from schemas.feedbacks import FeedbackCreate
from tools.limit import ip_rate_limit

feedbacks = APIRouter()


@feedbacks.post(
    "/api/feedbacks",
    dependencies=[Depends(ip_rate_limit("feedback", 10, 3600))]
)
async def submit_feedback(
    data: FeedbackCreate,
    current_user=Depends(get_user_info)
) -> dict[str, Any]:
    """提交反馈（需登录）。"""
    return await create_feedback(
        user_id=current_user["id"],
        content=data.content
    )
