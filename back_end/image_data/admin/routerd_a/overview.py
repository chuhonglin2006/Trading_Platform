"""管理员界面数据总预览接口"""
from typing import Any

from database.redis_config import get_redis
from fastapi import APIRouter, Depends

from admin.curd_a.admins import get_admin_info
from admin.curd_a.overview import get_all_data

admin_overview = APIRouter()



"""获取所有数据接口"""
@admin_overview.get("/api/admin/overview")
async def admin_overviews(
    admin = Depends(get_admin_info),
    redis = Depends(get_redis)
) -> dict[str,Any]:
    result = await get_all_data(redis)
    return result
