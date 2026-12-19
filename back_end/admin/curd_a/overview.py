"""管理员界面数据概览"""

import time
from datetime import date, datetime, timedelta
from typing import Any

from database.mysql_config import async_session_maker
from modles.order import Order
from modles.products import Product
from modles.reports import Report
from modles.user import User
from sqlalchemy import func, select

VISIT_TTL = 40 * 86400
ONLINE_WINDOW_SECONDS = 300


async def _redis_stat(redis, getter, default=0):
    if redis is None:
        return default
    try:
        value = await getter()
        return value if value is not None else default
    except Exception:
        return default


async def get_all_data(redis=None) -> dict[str, Any]:
    """获取管理员数据概览：用户、访问、在线、增长与交易数据。"""
    now = datetime.now()
    today = now.date()
    today_start = datetime.combine(today, datetime.min.time())
    start_7_days = today_start - timedelta(days=6)
    start_30_days = today_start - timedelta(days=29)

    async with async_session_maker() as session:
        total_users = await session.scalar(select(func.count(User.id))) or 0
        on_sale_products = await session.scalar(
            select(func.count(Product.id)).where(
                Product.status == "on_sale",
                Product.review_status == "approved"
            )
        ) or 0
        pending_products = await session.scalar(
            select(func.count(Product.id)).where(
                Product.review_status == "pending"
            )
        ) or 0
        total_orders = await session.scalar(select(func.count(Order.id))) or 0
        pending_reports = await session.scalar(
            select(func.count(Report.id)).where(Report.status == "pending")
        ) or 0

        new_users_today = await session.scalar(
            select(func.count(User.id)).where(User.created_at >= today_start)
        ) or 0
        new_users_week = await session.scalar(
            select(func.count(User.id)).where(User.created_at >= start_7_days)
        ) or 0
        new_users_month = await session.scalar(
            select(func.count(User.id)).where(User.created_at >= start_30_days)
        ) or 0
        monthly_active_users = await session.scalar(
            select(func.count(User.id)).where(
                User.last_login_at >= start_30_days
            )
        ) or 0

        growth_rows = (
            await session.execute(
                select(
                    func.date(User.created_at).label("day"),
                    func.count(User.id).label("count")
                )
                .where(User.created_at >= start_7_days)
                .group_by(func.date(User.created_at))
            )
        ).all()
        growth_map = {str(row.day): int(row.count) for row in growth_rows}

        total_sales_raw = await session.scalar(
            select(func.coalesce(func.sum(Order.price), 0)).where(
                Order.status == "completed"
            )
        )
        total_sales = float(total_sales_raw or 0)
        completed_orders = await session.scalar(
            select(func.count(Order.id)).where(Order.status == "completed")
        ) or 0
        today_sales_raw = await session.scalar(
            select(func.coalesce(func.sum(Order.price), 0)).where(
                Order.status == "completed",
                func.date(Order.completed_at) == today
            )
        )
        today_sales = float(today_sales_raw or 0)
        first_sale_at = await session.scalar(
            select(func.min(Order.completed_at)).where(
                Order.status == "completed"
            )
        )

    user_growth = []
    for offset in range(7):
        day = start_7_days.date() + timedelta(days=offset)
        user_growth.append({
            "date": day.isoformat(),
            "label": f"{day.month}/{day.day}",
            "count": growth_map.get(day.isoformat(), 0),
        })

    if first_sale_at:
        first_day = first_sale_at.date() if isinstance(first_sale_at, datetime) else first_sale_at
        active_days = max((today - first_day).days + 1, 1)
    else:
        active_days = 1
    avg_daily_sales = round(total_sales / active_days, 2)

    today_key = today.strftime("%Y%m%d")
    online_users = await _redis_stat(
        redis,
        lambda: redis.zcount(
            "stats:online:users",
            time.time() - ONLINE_WINDOW_SECONDS,
            time.time()
        )
    )
    today_visits = await _redis_stat(
        redis,
        lambda: redis.scard(f"stats:visit:{today_key}")
    )
    today_pv = await _redis_stat(
        redis,
        lambda: redis.get(f"stats:pv:{today_key}")
    )
    total_visits = await _redis_stat(
        redis,
        lambda: redis.get("stats:visit:total")
    )

    return {
        "code": 200,
        "message": "获取数据概览成功",
        "data": {
            "total_users": total_users,
            "on_sale_products": on_sale_products,
            "pending_products": pending_products,
            "total_orders": total_orders,
            "pending_reports": pending_reports,
            "new_users_today": new_users_today,
            "new_users_week": new_users_week,
            "new_users_month": new_users_month,
            "monthly_active_users": monthly_active_users,
            "user_growth": user_growth,
            "total_sales": total_sales,
            "avg_daily_sales": avg_daily_sales,
            "completed_orders": completed_orders,
            "today_sales": today_sales,
            "today_visits": int(today_visits or 0),
            "today_pv": int(today_pv or 0),
            "total_visits": int(total_visits or 0),
            "online_users": int(online_users or 0),
        },
    }
