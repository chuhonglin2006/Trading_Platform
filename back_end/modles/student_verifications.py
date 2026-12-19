"""本校学生认证申请模型类"""

from datetime import datetime

from sqlalchemy import CHAR, DateTime, Enum, ForeignKey, Index, String, func
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import Mapped, mapped_column

from modles.base import Base


class StudentVerification(Base):
    """用户提交的本校学生认证申请。认证状态由是否已有 approved 记录推导。"""

    __tablename__ = "student_verifications"
    __table_args__ = (
        Index(
            "idx_student_verifications_user_created",
            "user_id",
            "created_at",
        ),
        Index(
            "idx_student_verifications_status_created",
            "status",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
    )

    user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("users.id"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(String(50), nullable=False)

    student_id: Mapped[str] = mapped_column(String(30), nullable=False)

    enrollment_month: Mapped[str] = mapped_column(CHAR(7), nullable=False)

    cover_image: Mapped[str] = mapped_column(String(255), nullable=False)

    first_page_image: Mapped[str] = mapped_column(String(255), nullable=False)

    status: Mapped[str] = mapped_column(
        Enum("pending", "approved", "rejected"),
        nullable=False,
        default="pending",
    )

    reject_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False,
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    reviewed_by: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("admins.id"),
        nullable=True,
    )
