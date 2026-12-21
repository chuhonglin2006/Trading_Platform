"""管理员界面反馈接口"""
from typing import Any

from fastapi import APIRouter, Depends

from admin.curd_a.admins import get_admin_info
from admin.curd_a.feedbacks import get_all_feedbacks

admin_feedbacks = APIRouter()


@admin_feedbacks.get("/api/admin/feedbacks")
async def admin_get_all_feedbacks(
    admin=Depends(get_admin_info)
) -> dict[str, Any]:
    """获取所有反馈接口"""
    return await get_all_feedbacks()
