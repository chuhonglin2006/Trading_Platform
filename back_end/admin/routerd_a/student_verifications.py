"""管理员界面本校学生认证接口"""
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from admin.curd_a.admins import get_admin_info
from admin.curd_a.student_verifications import (
    get_student_verification_image,
    get_student_verification_list,
    review_student_verification,
)
from admin.shemas_a.student_verifications import StudentVerificationRejectRequest
from database.redis_config import get_redis

admin_student_verifications = APIRouter()


@admin_student_verifications.get("/api/admin/student-verifications")
async def admin_get_student_verifications(
    status_filter: str = Query("pending", alias="status"),
    admin=Depends(get_admin_info),
) -> dict[str, Any]:
    """按审核状态获取认证申请列表，默认待审核。"""
    return await get_student_verification_list(status_filter)


@admin_student_verifications.get(
    "/api/admin/student-verifications/{verification_id}/images/{image_type}"
)
async def admin_get_student_verification_image(
    verification_id: int,
    image_type: str,
    admin=Depends(get_admin_info),
):
    """管理员鉴权读取学生证照片，设置私有缓存策略。"""
    path, media_type = await get_student_verification_image(
        verification_id,
        image_type,
    )
    return FileResponse(
        path=str(path),
        media_type=media_type,
        headers={"Cache-Control": "private, no-store"},
    )


@admin_student_verifications.post(
    "/api/admin/student-verifications/{verification_id}/approve"
)
async def admin_approve_student_verification(
    verification_id: int,
    admin=Depends(get_admin_info),
    redis=Depends(get_redis),
) -> dict[str, Any]:
    """审核通过申请。"""
    return await review_student_verification(
        redis=redis,
        verification_id=verification_id,
        admin_id=admin["admin_id"],
        approved=True,
    )


@admin_student_verifications.post(
    "/api/admin/student-verifications/{verification_id}/reject"
)
async def admin_reject_student_verification(
    verification_id: int,
    data: StudentVerificationRejectRequest,
    admin=Depends(get_admin_info),
    redis=Depends(get_redis),
) -> dict[str, Any]:
    """驳回申请，原因必填。"""
    return await review_student_verification(
        redis=redis,
        verification_id=verification_id,
        admin_id=admin["admin_id"],
        approved=False,
        reject_reason=data.reason,
    )
