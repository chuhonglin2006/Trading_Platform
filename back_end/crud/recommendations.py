"""猜你喜欢：根据用户最近搜索词推荐在售商品。

推荐分 = 关键词匹配分 + 卖家加成 + 热度分：

    match        = Σ 关键词权重 × (标题命中 10 + 描述命中 4 + 分类命中 3)
    seller_bonus = 已认证 1.0 + 信用分 × 0.01（信用分封顶 100，最高 1.0）
    heat         = 0.05 × ln(1 + 浏览量)（浏览量封顶 100 万，最高约 0.69）
    recommend    = match + seller_bonus + heat

卖家加成（最高 2.0）与热度分（最高约 0.69）合计约 2.69，仍小于单个关键词
的最低匹配分（分类命中 3.0 × 30 天时最低权重约 1.0256，约 3.08），因此相关性
始终优先。排序在 MySQL 中完成：先用窗口函数按卖家分组取前 3，
再按推荐分和 id 倒序取前 20，不在 Python 中加载全部商品排序。
"""
import json
import random
from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import selectinload

from crud.produces import build_list_item
from database.mysql_config import async_session_maker
from modles.category import Category
from modles.products import Product
from modles.student_verifications import StudentVerification
from modles.user import User
from tools.logger import get_logger
from tools.product_cache_version import get_product_cache_version
from tools.search_history import (
    get_recommendation_version,
    get_weighted_search_terms,
)

mysql_logger = get_logger(__name__, "mysql")
redis_logger = get_logger(__name__, "redis")

# 推荐结果条数与同一卖家的曝光上限
RECOMMEND_MAX_ITEMS = 20
RECOMMEND_MAX_PER_SELLER = 3

# 关键词匹配权重（标题 > 仅描述 > 分类）
RECOMMEND_TITLE_SCORE = 10.0
RECOMMEND_DESCRIPTION_SCORE = 4.0
RECOMMEND_CATEGORY_SCORE = 3.0

# 卖家加成：认证 + 信用分，整体权重刻意小于匹配分
RECOMMEND_SELLER_VERIFIED_BONUS = 1.0
RECOMMEND_SELLER_CREDIT_BONUS = 0.01
RECOMMEND_SELLER_CREDIT_MAX = 100.0

# 少量热度分：浏览量取对数，避免高浏览量完全压过相关性
RECOMMEND_VIEW_BONUS = 0.05
RECOMMEND_VIEW_MAX = 1_000_000

# Redis 缓存：非空 5 分钟（加随机抖动），空结果只缓存很短时间防穿透
RECOMMEND_CACHE_TTL_SECONDS = 300
RECOMMEND_CACHE_TTL_JITTER_SECONDS = 60
RECOMMEND_EMPTY_CACHE_TTL_SECONDS = 30
RECOMMEND_EMPTY_CACHE_TTL_JITTER_SECONDS = 10

RECOMMEND_CACHE_KEY_PREFIX = "recommend:list:"


def recommendation_cache_key(
    user_id: int,
    user_version: str,
    product_version: str,
) -> str:
    """推荐缓存 key 同时带用户版本号和商品聚合版本号。

    - 用户产生新搜索 / 清除搜索记录：递增 ``recommend:ver:{user_id}``；
    - 商品状态、卖家认证或信用分变化：现有逻辑递增商品版本号；
    任一变化都会让旧 key 不再被引用，旧值只靠短 TTL 自然过期。
    """
    return (
        f"{RECOMMEND_CACHE_KEY_PREFIX}u{user_id}:"
        f"pv{product_version}:v{user_version}"
    )


def build_recommendation_id_stmt(user_id: int, terms: list[dict[str, Any]]):
    """构造推荐商品 id 查询：匹配分 + 卖家加成 + 热度，按卖家限流后取前 20。"""
    match_expr = None
    match_conditions = []
    for term in terms:
        keyword = term["keyword"]
        weight = float(term["weight"])
        name_hit = Product.name.contains(keyword, autoescape=True)
        description_hit = Product.description.contains(keyword, autoescape=True)
        category_name_hit = Category.name.contains(keyword, autoescape=True)
        category_key_hit = Category.key.contains(keyword, autoescape=True)
        score_expr = (
            case((name_hit, RECOMMEND_TITLE_SCORE), else_=0.0)
            + case((description_hit, RECOMMEND_DESCRIPTION_SCORE), else_=0.0)
            + case((category_name_hit, RECOMMEND_CATEGORY_SCORE), else_=0.0)
            + case((category_key_hit, RECOMMEND_CATEGORY_SCORE), else_=0.0)
        )
        weighted_expr = weight * score_expr
        match_expr = weighted_expr if match_expr is None else match_expr + weighted_expr
        match_conditions.append(
            or_(
                name_hit,
                description_hit,
                category_name_hit,
                category_key_hit,
            )
        )

    match_score = func.coalesce(func.sum(match_expr), 0.0)

    verified_exists = (
        select(StudentVerification.id)
        .where(
            StudentVerification.user_id == Product.seller_id,
            StudentVerification.status == "approved",
        )
        .exists()
    )
    credit_score = func.least(
        func.greatest(func.coalesce(User.credit_score, 0.0), 0.0),
        RECOMMEND_SELLER_CREDIT_MAX,
    )
    seller_bonus = (
        case((verified_exists, RECOMMEND_SELLER_VERIFIED_BONUS), else_=0.0)
        + RECOMMEND_SELLER_CREDIT_BONUS * credit_score
    )
    heat = RECOMMEND_VIEW_BONUS * func.ln(
        1.0
        + func.least(
            func.greatest(func.coalesce(Product.view_count, 0), 0),
            RECOMMEND_VIEW_MAX,
        )
    )
    recommend_score = (match_score + seller_bonus + heat).label("recommend_score")

    # 每个关键词至少命中一个字段，且只推荐在售、审核通过、不是自己发布的商品
    base = (
        select(
            Product.id.label("id"),
            Product.seller_id.label("seller_id"),
            recommend_score,
        )
        .select_from(Product)
        # 推荐候选必须经过 (status, review_status) 联合索引筛选。
        # 在售商品通常占多数，MySQL 优化器在小表上可能放弃索引而选择全表扫描；
        # 这里显式强制走 ix_products_list，避免推荐查询随数据分布退化为全表扫描。
        .with_hint(Product, "FORCE INDEX (ix_products_list)", "mysql")
        .join(User, User.id == Product.seller_id)
        .outerjoin(Category, Category.id == Product.category_id)
        .where(
            Product.status == "on_sale",
            Product.review_status == "approved",
            Product.seller_id != user_id,
            or_(*match_conditions),
        )
        .group_by(
            Product.id,
            Product.seller_id,
            seller_bonus,
            heat,
        )
        .subquery()
    )
    ranked = (
        select(
            base.c.id.label("id"),
            base.c.recommend_score.label("recommend_score"),
            func.row_number()
            .over(
                partition_by=base.c.seller_id,
                order_by=(base.c.recommend_score.desc(), base.c.id.desc()),
            )
            .label("seller_rank"),
        )
        .subquery()
    )
    return (
        select(ranked.c.id)
        .where(ranked.c.seller_rank <= RECOMMEND_MAX_PER_SELLER)
        .order_by(ranked.c.recommend_score.desc(), ranked.c.id.desc())
        .limit(RECOMMEND_MAX_ITEMS)
    )


async def get_recommended_products(
    user_id: int,
    terms: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """在 MySQL 中计算推荐顺序，再只加载最终入选的至多 20 个商品。"""
    id_stmt = build_recommendation_id_stmt(user_id, terms)

    async with async_session_maker() as session:
        id_rows = (await session.execute(id_stmt)).scalars().all()
        product_ids = [int(row) for row in id_rows]
        if not product_ids:
            return []

        product_stmt = (
            select(Product)
            .where(Product.id.in_(product_ids))
            .options(
                selectinload(Product.category),
                selectinload(Product.seller),
                selectinload(Product.images),
            )
        )
        products = (await session.execute(product_stmt)).scalars().all()

    by_id = {product.id: product for product in products}
    ordered_products = [
        by_id[product_id]
        for product_id in product_ids
        if product_id in by_id
    ]
    return [build_list_item(product) for product in ordered_products]


async def get_recommendations(redis, user_id: int) -> dict[str, Any]:
    """读取用户搜索词并返回「猜你喜欢」商品列表，结果缓存在 Redis。"""
    terms = await get_weighted_search_terms(redis, user_id)
    if not terms:
        return {"code": 200, "message": "获取推荐成功", "data": []}

    user_version = await get_recommendation_version(redis, user_id)
    product_version = await get_product_cache_version(redis)
    cache_key = recommendation_cache_key(user_id, user_version, product_version)

    try:
        cached = await redis.get(cache_key)
        if cached is not None:
            parsed = json.loads(cached)
            if (
                isinstance(parsed, dict)
                and parsed.get("code") == 200
                and isinstance(parsed.get("data"), list)
            ):
                redis_logger.debug(
                    "推荐结果Redis缓存命中 user_id=%s key=%s",
                    user_id,
                    cache_key,
                )
                return parsed
            redis_logger.warning(
                "推荐缓存内容异常，已删除 user_id=%s key=%s",
                user_id,
                cache_key,
            )
            await redis.delete(cache_key)
    except Exception:
        redis_logger.exception(
            "推荐结果Redis缓存读取失败 user_id=%s key=%s",
            user_id,
            cache_key,
        )

    mysql_logger.debug(
        "推荐缓存未命中，查询MySQL user_id=%s keywords=%s",
        user_id,
        [term["keyword"] for term in terms],
    )
    items = await get_recommended_products(user_id, terms)
    result = {"code": 200, "message": "获取推荐成功", "data": items}
    payload = jsonable_encoder(result)

    if items:
        ttl = RECOMMEND_CACHE_TTL_SECONDS + random.randint(
            0, RECOMMEND_CACHE_TTL_JITTER_SECONDS
        )
    else:
        ttl = RECOMMEND_EMPTY_CACHE_TTL_SECONDS + random.randint(
            0, RECOMMEND_EMPTY_CACHE_TTL_JITTER_SECONDS
        )
    try:
        await redis.set(cache_key, json.dumps(payload, ensure_ascii=False), ex=ttl)
    except Exception:
        redis_logger.exception(
            "推荐结果Redis缓存写入失败 user_id=%s key=%s",
            user_id,
            cache_key,
        )
    return payload
