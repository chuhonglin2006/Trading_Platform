"""本校学生认证用户端接口"""
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import ValidationError

from crud.student_verifications import (
    get_my_student_verification,
    submit_student_verification,
)
from crud.users import get_user_info
from schemas.student_verifications import StudentVerificationCreate
from tools.limit import ip_rate_limit

student_verifications = APIRouter()


def _validation_error_message(exc: ValidationError) -> str:
    errors = exc.errors()
    if errors:
        message = str(errors[0].get("msg", "提交的信息不正确"))
        prefix = "Value error, "
        if message.startswith(prefix):
            return message[len(prefix):]
        return message
    return "提交的信息不正确"


@student_verifications.get("/api/student-verifications/me")
async def get_my_student_verification_api(
    current_user=Depends(get_user_info),
) -> dict[str, Any]:
    """获取当前用户认证状态与最近一次申请（供“我的”页面展示）。"""
    return await get_my_student_verification(current_user["id"])


@student_verifications.post(
    "/api/student-verifications",
    dependencies=[Depends(ip_rate_limit("student_verification_submit", 10, 3600))],
)
async def submit_student_verification_api(
    name: str = Form(""),
    student_id: str = Form(""),
    enrollment_month: str = Form(""),
    cover_image: UploadFile | None = File(None),
    first_page_image: UploadFile | None = File(None),
    current_user=Depends(get_user_info),
) -> dict[str, Any]:
    """提交本校学生认证申请（multipart/form-data，两张图片均必填）。"""
    try:
        data = StudentVerificationCreate(
            name=name,
            student_id=student_id,
            enrollment_month=enrollment_month,
        )
    except ValidationError as exc:
        detail = _validation_error_message(exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail,
        ) from exc

    return await submit_student_verification(
        user_id=current_user["id"],
        name=data.name,
        student_id=data.student_id,
        enrollment_month=data.enrollment_month,
        cover_image=cover_image,
        first_page_image=first_page_image,
    )
