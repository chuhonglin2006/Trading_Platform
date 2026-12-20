"""订单模型类"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from modles.base import Base


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_auto_receive", "status", "auto_receive_at"),
        Index("ix_orders_auto_complete", "status", "received_at"),
        Index("ix_orders_buyer_created", "buyer_id", "created_at", "id"),
        Index("ix_orders_seller_created", "seller_id", "created_at", "id"),
        Index("ix_orders_cancelled_by_time", "cancelled_by", "cancelled_at"),
        Index("ix_orders_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    order_no: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        unique=True
    )

    buyer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    seller_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id"),
        nullable=False,
        index=True
    )

    price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        Enum(
            "pending",
            "received",
            "completed",
            "cancelled"
        ),
        nullable=False,
        default="pending"
    )

    # =========================
    # 交易安排
    # =========================

    meeting_location: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    meeting_time: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )

    # =========================
    # 时间
    # =========================

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp()
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )

    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )

    # 手动取消人（买家或卖家）；系统自动取消为空，用于统计频繁取消
    cancelled_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=True
    )

    received_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )

    auto_receive_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True
    )

    # =========================
    # 双方交易安排确认
    # =========================

    buyer_meeting_confirmed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False
    )

    seller_meeting_confirmed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False
    )

    # =========================
    # 关系
    # =========================

    buyer = relationship(
        "User",
        foreign_keys=[buyer_id],
        back_populates="buyer_orders"
    )

    seller = relationship(
        "User",
        foreign_keys=[seller_id],
        back_populates="seller_orders"
    )

    product = relationship(
        "Product",
        foreign_keys=[product_id],
        back_populates="orders"
    )

    chat_conversation = relationship(
        "ChatConversation",
        back_populates="order",
        uselist=False,
        cascade="all, delete-orphan"
    )
