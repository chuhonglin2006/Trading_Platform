"""管理员校区管理接口"""

from typing import Any

from database.redis_config import get_redis
from fastapi import APIRouter, Depends

from admin.curd_a.admins import get_admin_info
from admin.shemas_a.campuses import CampusCreateRequest, CampusUpdateRequest
from crud.campuses import (
    admin_list_campuses,
    create_campus,
    delete_campus,
    get_campus_info,
    update_campus,
)

admin_campuses = APIRouter()


@admin_campuses.get("/api/admin/campuses")
async def admin_get_campuses(
    admin: dict = Depends(get_admin_info),
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await admin_list_campuses(redis)


@admin_campuses.get("/api/admin/campuses/{campus_id}")
async def admin_get_campus(
    campus_id: int,
    admin: dict = Depends(get_admin_info)
) -> dict[str, Any]:
    return await get_campus_info(campus_id)


@admin_campuses.post("/api/admin/campuses")
async def admin_create_campus(
    data: CampusCreateRequest,
    admin: dict = Depends(get_admin_info),
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await create_campus(
        redis=redis,
        name=data.name,
        sort_order=data.sort_order,
        is_active=data.is_active,
    )


@admin_campuses.patch("/api/admin/campuses/{campus_id}")
async def admin_update_campus(
    campus_id: int,
    data: CampusUpdateRequest,
    admin: dict = Depends(get_admin_info),
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await update_campus(
        redis=redis,
        campus_id=campus_id,
        **data.model_dump(exclude_unset=True),
    )


@admin_campuses.delete("/api/admin/campuses/{campus_id}")
async def admin_delete_campus(
    campus_id: int,
    admin: dict = Depends(get_admin_info),
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await delete_campus(redis=redis, campus_id=campus_id)
