"""本校学生认证接口函数"""
from datetime import datetime
from typing import Any

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select

from database.mysql_config import async_session_maker
from modles.student_verifications import StudentVerification
from modles.user import User
from tools.logger import get_logger
from tools.student_verification_storage import (
    delete_student_verification_images,
    save_student_verification_images,
)

logger = get_logger(__name__, "python")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _application_data(verification: StudentVerification) -> dict[str, Any]:
    """返回给申请人本人的基础信息，不包含两张学生证照片。"""
    return {
        "id": verification.id,
        "name": verification.name,
        "student_id": verification.student_id,
        "enrollment_month": verification.enrollment_month,
        "status": verification.status,
        "reject_reason": verification.reject_reason,
        "created_at": _iso(verification.created_at),
        "reviewed_at": _iso(verification.reviewed_at),
    }


async def get_my_student_verification(user_id: int) -> dict[str, Any]:
    """获取当前用户的最新认证申请及认证状态。"""
    async with async_session_maker() as session:
        latest = (
            await session.execute(
                select(StudentVerification)
                .where(StudentVerification.user_id == user_id)
                .order_by(
                    StudentVerification.created_at.desc(),
                    StudentVerification.id.desc(),
                )
                .limit(1)
            )
        ).scalar_one_or_none()

        approved_id = await session.scalar(
            select(StudentVerification.id)
            .where(
                StudentVerification.user_id == user_id,
                StudentVerification.status == "approved",
            )
            .limit(1)
        )
        is_verified = approved_id is not None
        application = _application_data(latest) if latest is not None else None

        if is_verified:
            result_status = "approved"
        elif latest is not None:
            result_status = latest.status
        else:
            result_status = "none"

        return {
            "code": 200,
            "message": "获取认证状态成功",
            "data": {
                "status": result_status,
                "is_verified": is_verified,
                "reject_reason": (
                    latest.reject_reason
                    if latest is not None and latest.status == "rejected"
                    else None
                ),
                "application": application,
            },
        }


async def submit_student_verification(
    user_id: int,
    name: str,
    student_id: str,
    enrollment_month: str,
    cover_image: UploadFile | None,
    first_page_image: UploadFile | None,
) -> dict[str, Any]:
    """提交本校学生认证申请：先校验并保存私有图片，再在行锁内检查并新增申请。"""
    if cover_image is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请上传学生证封面",
        )
    if first_page_image is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请上传学生证第一页内容",
        )

    cover_name, first_name = await save_student_verification_images(
        cover_image,
        first_page_image,
    )

    try:
        async with async_session_maker() as session, session.begin():
            # 锁用户行，串行化同一用户的并发提交，避免同时产生两条待审核申请
            locked_user = await session.scalar(
                select(User.id)
                .where(User.id == user_id)
                .with_for_update()
            )
            if locked_user is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="用户不存在",
                )

            applications = (
                await session.execute(
                    select(
                        StudentVerification.id,
                        StudentVerification.status,
                    )
                    .where(StudentVerification.user_id == user_id)
                    .with_for_update()
                )
            ).all()

            if any(row.status == "approved" for row in applications):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="你已经通过本校学生认证，无需重复提交",
                )
            if any(row.status == "pending" for row in applications):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="你已有待审核的认证申请，请耐心等待审核结果",
                )

            verification = StudentVerification(
                user_id=user_id,
                name=name,
                student_id=student_id,
                enrollment_month=enrollment_month,
                cover_image=cover_name,
                first_page_image=first_name,
                status="pending",
                reject_reason=None,
                reviewed_at=None,
                reviewed_by=None,
            )
            session.add(verification)
            await session.flush()
            await session.refresh(verification)

            data = _application_data(verification)
            data["is_verified"] = False
            response = {
                "code": 200,
                "message": "认证申请已提交，请等待审核",
                "data": data,
            }
            verification_id = verification.id
    except Exception:
        # 提交失败（重复提交、并发冲突、数据库异常等）时不留下孤儿图片
        await delete_student_verification_images(cover_name, first_name)
        raise

    logger.info(
        "本校学生认证申请提交成功 verification_id=%s user_id=%s",
        verification_id,
        user_id,
    )
    return response
