"""商品综合排序分：认证加成 + 信用分加成 + 新鲜度分。

排序分由后台写入 ``products.rank_score``，列表/搜索只按该字段和 id 排序。
权重集中放在这里，后续调整只需要改常量并重新初始化分数。
"""
import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from database.mysql_config import async_session_maker
from modles.products import Product
from modles.student_verifications import StudentVerification
from modles.user import User

# 排序权重（调整后需重新计算已有商品分数）
RANK_WEIGHT_VERIFIED = 30.0       # 已通过本校学生认证
RANK_WEIGHT_CREDIT = 0.5          # 每 1 分信用分
RANK_WEIGHT_FRESHNESS = 40.0      # 发布时间带来的最高新鲜度分
RANK_FRESHNESS_HALF_LIFE_DAYS = 7.0  # 新鲜度每 7 天减半
RANK_SCORE_DECIMALS = 4

# 后台刷新新鲜度分的间隔
RANK_REFRESH_INTERVAL_SECONDS = 300

_RANK_FORMULA_SQL = (
    "ROUND("
    "IF(sv.user_id IS NULL, 0, :wv) "
    "+ :wc * GREATEST(COALESCE(u.credit_score, 0), 0) "
    "+ :wf * POW(0.5, GREATEST(TIMESTAMPDIFF(SECOND, p.created_at, NOW()), 0) / :decay), "
    f"{RANK_SCORE_DECIMALS})"
)


def _rank_params() -> dict[str, Any]:
    return {
        "wv": RANK_WEIGHT_VERIFIED,
        "wc": RANK_WEIGHT_CREDIT,
        "wf": RANK_WEIGHT_FRESHNESS,
        "decay": RANK_FRESHNESS_HALF_LIFE_DAYS * 86400,
    }


def calculate_rank_score(
    is_verified: bool,
    credit_score: Decimal | float | int | None,
    created_at: datetime.datetime | None,
    now: datetime.datetime | None = None,
) -> float:
    """按统一公式计算综合排序分（保留 4 位小数）。"""
    now = now or datetime.datetime.now()
    credit = max(float(credit_score or 0), 0.0)
    if created_at is None:
        age_seconds = 0.0
    else:
        age_seconds = max((now - created_at).total_seconds(), 0.0)

    half_life_seconds = RANK_FRESHNESS_HALF_LIFE_DAYS * 86400
    freshness = RANK_WEIGHT_FRESHNESS * (0.5 ** (age_seconds / half_life_seconds))
    score = (
        (RANK_WEIGHT_VERIFIED if is_verified else 0.0)
        + RANK_WEIGHT_CREDIT * credit
        + freshness
    )
    return round(score, RANK_SCORE_DECIMALS)


async def apply_product_rank_score(session: AsyncSession, product: Product) -> float:
    """在调用方事务内计算单个商品排序分并赋值（审核通过时使用）。"""
    credit_score = await session.scalar(
        select(User.credit_score).where(User.id == product.seller_id)
    )
    approved_verification = await session.scalar(
        select(StudentVerification.id)
        .where(
            StudentVerification.user_id == product.seller_id,
            StudentVerification.status == "approved",
        )
        .limit(1)
    )
    score = calculate_rank_score(
        approved_verification is not None,
        credit_score,
        product.created_at,
    )
    product.rank_score = Decimal(str(score))
    return score


async def refresh_seller_product_ranks(seller_id: int) -> int:
    """卖家认证状态 / 信用分变化后，批量重算该卖家名下所有商品分数。"""
    stmt = text(
        f"""
        UPDATE products p
        JOIN users u ON u.id = p.seller_id
        LEFT JOIN (
            SELECT DISTINCT user_id
            FROM student_verifications
            WHERE status = 'approved'
        ) sv ON sv.user_id = p.seller_id
        SET p.rank_score = {_RANK_FORMULA_SQL}
        WHERE p.seller_id = :seller_id
        """
    )
    params = _rank_params()
    params["seller_id"] = seller_id
    async with async_session_maker() as session:
        result = await session.execute(stmt, params)
        await session.commit()
        return int(result.rowcount or 0)


async def refresh_all_product_ranks() -> int:
    """刷新在售/下架且已审核通过商品的新鲜度分（后台定时任务使用）。"""
    stmt = text(
        f"""
        UPDATE products p
        JOIN users u ON u.id = p.seller_id
        LEFT JOIN (
            SELECT DISTINCT user_id
            FROM student_verifications
            WHERE status = 'approved'
        ) sv ON sv.user_id = p.seller_id
        SET p.rank_score = {_RANK_FORMULA_SQL}
        WHERE p.review_status = 'approved'
          AND p.status IN ('on_sale', 'off_sale')
        """
    )
    async with async_session_maker() as session:
        result = await session.execute(stmt, _rank_params())
        await session.commit()
        return int(result.rowcount or 0)
