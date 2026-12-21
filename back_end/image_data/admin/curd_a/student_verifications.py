"""管理员后台本校学生认证接口函数"""
import asyncio
import html
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import aliased

from admin.modles_a.admins import Admin
from crud.users import invalidate_user
from crud.produces import refresh_seller_rank_and_invalidate
from database.mysql_config import async_session_maker
from modles.student_verifications import StudentVerification
from modles.user import User
from tools.email import send_email
from tools.logger import get_logger
from tools.student_verification_storage import (
    get_student_verification_image_path,
    get_student_verification_media_type,
)

logger = get_logger(__name__, "python")

_REVIEW_STATUSES = ("pending", "approved", "rejected")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def get_student_verification_list(
    status_filter: str = "pending",
) -> dict[str, Any]:
    """按状态获取全部认证申请（默认待审核），附带用户与审核管理员信息。"""
    if status_filter not in _REVIEW_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="审核状态不合法",
        )

    reviewer = aliased(Admin)
    stmt = (
        select(
            StudentVerification,
            User.username,
            User.email,
            reviewer.username.label("reviewer_name"),
        )
        .outerjoin(User, StudentVerification.user_id == User.id)
        .outerjoin(
            reviewer,
            StudentVerification.reviewed_by == reviewer.id,
        )
        .where(StudentVerification.status == status_filter)
        .order_by(
            StudentVerification.created_at.desc(),
            StudentVerification.id.desc(),
        )
    )

    async with async_session_maker() as session:
        rows = (await session.execute(stmt)).all()

    data: list[dict[str, Any]] = []
    for verification, username, email, reviewer_name in rows:
        data.append(
            {
                "id": verification.id,
                "user_id": verification.user_id,
                "username": username,
                "email": email,
                "name": verification.name,
                "student_id": verification.student_id,
                "enrollment_month": verification.enrollment_month,
                "status": verification.status,
                "reject_reason": verification.reject_reason,
                "created_at": _iso(verification.created_at),
                "reviewed_at": _iso(verification.reviewed_at),
                "reviewed_by": verification.reviewed_by,
                "reviewer_name": reviewer_name,
                "cover_image_url": (
                    f"/api/admin/student-verifications/{verification.id}"
                    "/images/cover"
                ),
                "first_page_image_url": (
                    f"/api/admin/student-verifications/{verification.id}"
                    "/images/first_page"
                ),
            }
        )

    return {
        "code": 200,
        "message": "获取本校认证申请列表成功",
        "data": data,
    }


async def get_student_verification_image(
    verification_id: int,
    image_type: str,
) -> tuple[Path, str]:
    """取得申请关联的私有图片路径和 MIME 类型。"""
    if image_type not in {"cover", "first_page"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="图片类型不正确",
        )

    async with async_session_maker() as session:
        row = (
            await session.execute(
                select(
                    StudentVerification.cover_image,
                    StudentVerification.first_page_image,
                ).where(StudentVerification.id == verification_id)
            )
        ).one_or_none()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="认证申请不存在",
        )

    file_name = row.cover_image if image_type == "cover" else row.first_page_image
    if not file_name:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="认证材料图片不存在",
        )

    path = get_student_verification_image_path(file_name)
    return path, get_student_verification_media_type(file_name)


def _build_review_email(
    username: str,
    approved: bool,
    reject_reason: str,
) -> tuple[str, str]:
    """构造审核结果邮件主题和正文；驳回原因写入前做 HTML 转义。"""
    if approved:
        subject = "本校学生认证审核通过"
        content = (
            f"您好，{username}：\n\n"
            "恭喜！您提交的本校学生认证申请已审核通过。\n"
            "您的账号现已完成本校学生认证，发布商品数量上限已提升至 100 件。\n\n"
            "感谢您对校园二手交易平台的支持。\n\n"
            "二手交易网站"
        )
        return subject, content

    subject = "本校学生认证审核未通过"
    safe_reason = html.escape(reject_reason)
    content = (
        f"您好，{username}：\n\n"
        "很抱歉，您提交的本校学生认证申请未通过审核。\n\n"
        f"驳回原因：{safe_reason}\n\n"
        "您可以根据上述原因修改申请材料后重新提交。\n\n"
        "二手交易网站"
    )
    return subject, content


async def review_student_verification(
    redis,
    verification_id: int,
    admin_id: int,
    approved: bool,
    reject_reason: str | None = None,
) -> dict[str, Any]:
    """审核一条待审核申请：行锁防并发，提交后清用户缓存，再发送结果邮件。"""
    reason = ""
    if not approved:
        reason = (reject_reason or "").strip()
        if not reason:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="驳回原因不能为空",
            )
        if len(reason) > 500:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="驳回原因不能超过500个字符",
            )

    async with async_session_maker() as session, session.begin():
        # 行锁保证两个管理员同时处理同一条申请时只有一个能成功，
        # 后来者看到的状态已不是 pending，直接返回明确提示，也不会重复发邮件。
        verification = (
            await session.execute(
                select(StudentVerification)
                .where(StudentVerification.id == verification_id)
                .with_for_update()
            )
        ).scalar_one_or_none()

        if verification is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="认证申请不存在",
            )
        if verification.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="该认证申请已处理，请刷新列表",
            )

        user = await session.scalar(
            select(User).where(User.id == verification.user_id)
        )
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="申请用户不存在",
            )

        now = datetime.now()
        verification.status = "approved" if approved else "rejected"
        verification.reviewed_by = admin_id
        verification.reviewed_at = now
        verification.reject_reason = None if approved else reason
        await session.flush()

        user_id = verification.user_id
        user_email = user.email
        username = user.username

        response = {
            "code": 200,
            "message": "审核通过成功" if approved else "驳回成功",
            "data": {
                "id": verification.id,
                "user_id": verification.user_id,
                "status": verification.status,
                "reject_reason": verification.reject_reason,
                "reviewed_by": verification.reviewed_by,
                "reviewed_at": _iso(verification.reviewed_at),
            },
        }

    # 事务提交成功后再做缓存失效，避免审核失败却提前清了缓存
    await invalidate_user(redis, user_id)
    if approved:
        await refresh_seller_rank_and_invalidate(redis, user_id)
    logger.info(
        "管理员审核本校学生认证 verification_id=%s admin_id=%s status=%s",
        verification_id,
        admin_id,
        response["data"]["status"],
    )

    # 邮件发送失败只记录日志，不影响已提交的审核结果
    subject, content = _build_review_email(username, approved, reason)
    try:
        await asyncio.to_thread(send_email, user_email, content, subject)
        logger.info(
            "学生认证审核结果邮件发送成功 verification_id=%s status=%s",
            verification_id,
            response["data"]["status"],
        )
    except Exception:
        logger.exception(
            "学生认证审核结果邮件发送失败 verification_id=%s status=%s",
            verification_id,
            response["data"]["status"],
        )

    return response
