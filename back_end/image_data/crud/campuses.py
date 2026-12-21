"""校区相关接口函数"""

import json
from typing import Any

from database.mysql_config import async_session_maker
from fastapi import HTTPException, status
from modles.campus import Campus
from modles.products import Product
from modles.user import User
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from tools.logger import get_logger

logger = get_logger(__name__, "python")

CAMPUS_CACHE_KEY = "product:campuses"
CAMPUS_CACHE_TTL = 300


def _serialize(campus: Campus) -> dict[str, Any]:
    return {
        "id": campus.id,
        "name": campus.name,
        "is_active": bool(campus.is_active),
        "sort_order": campus.sort_order,
    }


def _clean_name(name: str | None) -> str:
    name = (name or "").strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="校区名称不能为空"
        )
    if len(name) > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="校区名称不能超过50个字符"
        )
    return name


async def invalidate_campus_cache(redis) -> None:
    try:
        await redis.delete(CAMPUS_CACHE_KEY)
    except Exception:
        logger.exception("校区缓存删除失败")


async def get_public_campuses(redis) -> dict[str, Any]:
    """前台校区列表：只返回启用中的校区，按排序值和ID排序。"""
    try:
        cached = await redis.get(CAMPUS_CACHE_KEY)
        if cached:
            return {
                "code": 200,
                "message": "获取成功",
                "data": {"campuses": json.loads(cached)},
            }
    except Exception:
        logger.exception("校区缓存读取失败")

    async with async_session_maker() as session:
        campuses = (
            await session.execute(
                select(Campus)
                .where(Campus.is_active.is_(True))
                .order_by(Campus.sort_order, Campus.id)
            )
        ).scalars().all()

    data = [_serialize(campus) for campus in campuses]
    try:
        await redis.set(
            CAMPUS_CACHE_KEY,
            json.dumps(data, ensure_ascii=False),
            ex=CAMPUS_CACHE_TTL
        )
    except Exception:
        logger.exception("校区缓存写入失败")

    return {"code": 200, "message": "获取成功", "data": {"campuses": data}}


async def admin_list_campuses(redis=None) -> dict[str, Any]:
    """后台校区列表：包含已停用的校区。"""
    async with async_session_maker() as session:
        campuses = (
            await session.execute(
                select(Campus).order_by(Campus.sort_order, Campus.id)
            )
        ).scalars().all()
    return {
        "code": 200,
        "message": "获取校区列表成功",
        "data": {"campuses": [_serialize(campus) for campus in campuses]},
    }


async def get_campus_info(campus_id: int) -> dict[str, Any]:
    async with async_session_maker() as session:
        campus = await session.get(Campus, campus_id)
    if campus is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="校区不存在"
        )
    return {"code": 200, "message": "获取校区成功", "data": _serialize(campus)}


async def create_campus(
    redis,
    name: str,
    sort_order: int = 0,
    is_active: bool = True
) -> dict[str, Any]:
    name = _clean_name(name)
    async with async_session_maker() as session:
        campus = Campus(
            name=name,
            sort_order=int(sort_order or 0),
            is_active=bool(is_active),
        )
        session.add(campus)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="校区名称已存在"
            )
        await session.refresh(campus)

    await invalidate_campus_cache(redis)
    logger.info("校区创建成功 campus_id=%s name=%s", campus.id, campus.name)
    return {"code": 200, "message": "校区创建成功", "data": _serialize(campus)}


async def update_campus(
    redis,
    campus_id: int,
    name: str | None = None,
    sort_order: int | None = None,
    is_active: bool | None = None
) -> dict[str, Any]:
    renamed = False
    old_name = None
    campus = None

    async with async_session_maker() as session, session.begin():
        campus = (
            await session.execute(
                select(Campus).where(Campus.id == campus_id).with_for_update()
            )
        ).scalar_one_or_none()
        if campus is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="校区不存在"
            )

        old_name = campus.name
        if name is not None:
            new_name = _clean_name(name)
            if new_name != old_name:
                duplicate = await session.scalar(
                    select(Campus.id).where(
                        Campus.name == new_name,
                        Campus.id != campus_id
                    )
                )
                if duplicate:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="校区名称已存在"
                    )
                campus.name = new_name
                renamed = True
        if sort_order is not None:
            campus.sort_order = int(sort_order)
        if is_active is not None:
            campus.is_active = bool(is_active)

        if renamed:
            # 校区名同时冗余在商品和用户表，改名时要同步，避免数据对不上
            await session.execute(
                text("UPDATE products SET campus = :new WHERE campus = :old"),
                {"new": campus.name, "old": old_name}
            )
            await session.execute(
                text("UPDATE users SET campus = :new WHERE campus = :old"),
                {"new": campus.name, "old": old_name}
            )

    await invalidate_campus_cache(redis)
    if renamed:
        try:
            from tools.product_cache_version import bump_product_cache_version
            await bump_product_cache_version(redis)
        except Exception:
            logger.exception("校区改名后商品缓存刷新失败")
        logger.info(
            "校区改名成功 campus_id=%s old=%s new=%s",
            campus_id, old_name, campus.name
        )

    return {"code": 200, "message": "校区更新成功", "data": _serialize(campus)}


async def delete_campus(redis, campus_id: int) -> dict[str, Any]:
    async with async_session_maker() as session, session.begin():
        campus = (
            await session.execute(
                select(Campus).where(Campus.id == campus_id).with_for_update()
            )
        ).scalar_one_or_none()
        if campus is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="校区不存在"
            )

        name = campus.name
        product_count = (
            await session.execute(
                select(func.count(Product.id)).where(Product.campus == name)
            )
        ).scalar_one()
        user_count = (
            await session.execute(
                select(func.count(User.id)).where(User.campus == name)
            )
        ).scalar_one()

        if product_count or user_count:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"该校区正被 {product_count} 个商品、{user_count} 个用户使用，"
                    "请改为停用而不是删除"
                )
            )

        await session.delete(campus)

    await invalidate_campus_cache(redis)
    logger.info("校区删除成功 campus_id=%s name=%s", campus_id, name)
    return {"code": 200, "message": "校区删除成功", "data": {"id": campus_id}}
