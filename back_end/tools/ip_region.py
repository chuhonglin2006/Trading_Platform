"""客户端 IP 城市级归属地解析、缓存和商品发布地回填。"""

import ipaddress

from database.mysql_config import async_engine, async_session_maker
from sqlalchemy import or_, select, text
from sqlalchemy.orm import joinedload

from tools.add_ip_data_to_memory import search_ip_region
from tools.logger import get_logger

logger = get_logger(__name__, "python")

UNKNOWN_REGION = "未知"
REGION_CACHE_PREFIX = "ip:region:v3:"
REGION_CACHE_TTL = 7 * 24 * 3600
UNKNOWN_CACHE_TTL = 10 * 60
PRODUCT_REGION_CITY_MIGRATION_KEY = "migration:product_publish_city:v1"


def _valid_public_ip(value: str | None) -> str | None:
    try:
        ip = ipaddress.ip_address((value or "").strip())
    except ValueError:
        return None
    if not ip.is_global or ip.version != 4:
        return None
    return str(ip)


def _region_from_result(result: str) -> str:
    """XDB 格式为 国家|省份|城市|运营商|国家代码，优先返回城市。"""
    parts = [part.strip() for part in (result or "").split("|")]
    if not parts:
        return UNKNOWN_REGION

    def _valid(value: str | None) -> bool:
        return bool(value) and value != "0"

    country = parts[0] if len(parts) > 0 else ""
    province = parts[1] if len(parts) > 1 else ""
    city = parts[2] if len(parts) > 2 else ""

    if _valid(city):
        return city
    if _valid(province):
        return province
    if _valid(country):
        return country
    return UNKNOWN_REGION


async def get_ip_city(redis, ip: str | None) -> str:
    """返回 IP 所属城市（无城市数据时回退到省份/国家）；失败时返回“未知”。"""
    public_ip = _valid_public_ip(ip)
    if public_ip is None:
        return UNKNOWN_REGION

    cache_key = f"{REGION_CACHE_PREFIX}{public_ip}"
    try:
        cached = await redis.get(cache_key)
        if cached:
            return str(cached)
    except Exception:
        logger.exception("IP 归属地缓存读取失败 ip=%s", public_ip)

    region = _region_from_result(search_ip_region(public_ip))

    try:
        ttl = REGION_CACHE_TTL if region != UNKNOWN_REGION else UNKNOWN_CACHE_TTL
        await redis.set(cache_key, region, ex=ttl)
    except Exception:
        logger.exception("IP 归属地缓存写入失败 ip=%s", public_ip)

    return region


# 兼容旧调用方：字段名仍叫 ipProvince / publish_province，但值已精确到城市
async def get_ip_province(redis, ip: str | None) -> str:
    """兼容别名，实际返回城市级归属地。"""
    return await get_ip_city(redis, ip)


async def ensure_product_region_schema() -> None:
    """启动时只检查 products.publish_province 列是否存在，不再自动改表。"""
    async with async_engine.connect() as connection:
        exists = (
            await connection.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'products'
                      AND COLUMN_NAME = 'publish_province'
                    """
                )
            )
        ).scalar_one()

    if not exists:
        logger.error("products.publish_province 列不存在")
        raise RuntimeError(
            "数据库缺少 products.publish_province 列，请手动执行："
            "ALTER TABLE products ADD COLUMN publish_province VARCHAR(50) NULL AFTER campus;"
        )


async def backfill_product_publish_provinces(redis) -> None:
    """给上线前发布的商品补齐发布城市，避免旧商品显示为空。"""
    from modles.products import Product

    updated = 0
    try:
        async with async_session_maker() as session:
            products = (
                await session.execute(
                    select(Product)
                    .where(
                        or_(
                            Product.publish_province.is_(None),
                            Product.publish_province == "",
                        )
                    )
                    .options(joinedload(Product.seller))
                    .order_by(Product.id.desc())
                    .limit(100)
                )
            ).unique().scalars().all()

            for product in products:
                seller = product.seller
                ip = (
                    seller.last_login_ip
                    or seller.register_ip
                    if seller
                    else None
                )
                region = await get_ip_city(redis, ip)
                if region != UNKNOWN_REGION:
                    product.publish_province = region
                    updated += 1

            if updated:
                await session.commit()
    except Exception:
        logger.exception("历史商品发布城市回填失败")
        return

    if updated:
        try:
            from tools.product_cache_version import bump_product_cache_version
            await bump_product_cache_version(redis)
        except Exception:
            logger.exception("商品发布城市回填后的缓存刷新失败")
        logger.info("历史商品发布城市回填完成 updated=%s", updated)


async def upgrade_product_publish_regions(redis) -> None:
    """把已有的商品发布地（旧版是省份）统一升级为城市级，每个库只执行一次。"""
    from modles.products import Product

    try:
        done = await redis.get(PRODUCT_REGION_CITY_MIGRATION_KEY)
        if done:
            return
    except Exception:
        logger.exception("读取商品发布地城市迁移标记失败")

    updated_ids: list[int] = []
    try:
        async with async_session_maker() as session:
            products = (
                await session.execute(
                    select(Product)
                    .options(joinedload(Product.seller))
                    .order_by(Product.id)
                )
            ).unique().scalars().all()

            for product in products:
                seller = product.seller
                ip = (
                    seller.last_login_ip
                    or seller.register_ip
                    if seller
                    else None
                )
                region = await get_ip_city(redis, ip)
                if region != UNKNOWN_REGION and product.publish_province != region:
                    product.publish_province = region
                    updated_ids.append(product.id)

            if updated_ids:
                await session.commit()
    except Exception:
        logger.exception("历史商品发布地升级为城市失败")
        return

    if updated_ids:
        try:
            from tools.product_cache_version import bump_product_cache_version
            await bump_product_cache_version(redis)
            # 商品详情、我的商品、他人商品等缓存都含发布地，一并清理
            for pattern in (
                "product:detail:*",
                "my_product_info:*",
                "my_products:*",
                "others_products:*",
            ):
                async for key in redis.scan_iter(match=pattern):
                    await redis.delete(key)
        except Exception:
            logger.exception("商品发布地升级后的缓存刷新失败")

    try:
        await redis.set(
            PRODUCT_REGION_CITY_MIGRATION_KEY,
            "1",
            ex=365 * 24 * 3600,
        )
    except Exception:
        logger.exception("写入商品发布地城市迁移标记失败")

    logger.info(
        "商品发布地升级为城市完成 updated=%s", len(updated_ids)
    )
