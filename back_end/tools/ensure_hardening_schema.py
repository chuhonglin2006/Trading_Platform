"""启动时补齐订单防占单、图片缩略图与商品列表索引等加固结构。

这些结构来自「订单/图片/会话安全加固」以及商品综合排序相关改动。
已有数据库如果漏执行了 migrations 下的手工 SQL，启动时在这里做一次
幂等检查并补齐，避免 ORM 查询直接报 Unknown column / Key doesn't exist。
"""

from sqlalchemy import text

from database.mysql_config import async_engine
from tools.logger import get_logger

logger = get_logger(__name__, "mysql")


async def _column_exists(connection, table: str, column: str) -> bool:
    result = await connection.execute(
        text(
            """
            SELECT 1
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = :table_name
              AND COLUMN_NAME = :column_name
            LIMIT 1
            """
        ),
        {"table_name": table, "column_name": column},
    )
    return result.scalar() is not None


async def _index_exists(connection, table: str, index_name: str) -> bool:
    result = await connection.execute(
        text(
            """
            SELECT 1
            FROM information_schema.STATISTICS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = :table_name
              AND INDEX_NAME = :index_name
            LIMIT 1
            """
        ),
        {"table_name": table, "index_name": index_name},
    )
    return result.scalar() is not None


async def _foreign_key_exists(
    connection, table: str, constraint_name: str
) -> bool:
    result = await connection.execute(
        text(
            """
            SELECT 1
            FROM information_schema.TABLE_CONSTRAINTS
            WHERE CONSTRAINT_SCHEMA = DATABASE()
              AND TABLE_NAME = :table_name
              AND CONSTRAINT_NAME = :constraint_name
              AND CONSTRAINT_TYPE = 'FOREIGN KEY'
            LIMIT 1
            """
        ),
        {"table_name": table, "constraint_name": constraint_name},
    )
    return result.scalar() is not None


async def ensure_hardening_schema(engine=None) -> list[str]:
    """幂等补齐加固相关列、索引与外键，返回本次实际新增的结构名。

    :param engine: 可选异步引擎（测试时可指向临时库）；默认使用项目引擎。
    :return: 本次新增的结构名称列表
    """
    target_engine = engine or async_engine
    changes: list[str] = []

    async with target_engine.begin() as connection:
        # 1. orders.cancelled_by：手动取消订单的操作人，系统自动取消为空
        if not await _column_exists(connection, "orders", "cancelled_by"):
            await connection.execute(
                text(
                    "ALTER TABLE orders ADD COLUMN cancelled_by "
                    "BIGINT UNSIGNED NULL COMMENT "
                    "'手动取消操作人ID，系统自动取消为空' AFTER cancelled_at"
                )
            )
            changes.append("orders.cancelled_by")

        # 2. product_images.thumbnail_url：缩略图地址，旧图片为空时回退原图
        if not await _column_exists(connection, "product_images", "thumbnail_url"):
            await connection.execute(
                text(
                    "ALTER TABLE product_images ADD COLUMN thumbnail_url "
                    "VARCHAR(500) NULL COMMENT "
                    "'缩略图访问地址（旧图片为空，回退使用原图）' AFTER image_url"
                )
            )
            changes.append("product_images.thumbnail_url")

        # 3. 订单列表 / 自动任务 / 取消统计相关索引
        order_indexes = [
            (
                "ix_orders_buyer_created",
                "CREATE INDEX ix_orders_buyer_created "
                "ON orders (buyer_id, created_at, id)",
            ),
            (
                "ix_orders_seller_created",
                "CREATE INDEX ix_orders_seller_created "
                "ON orders (seller_id, created_at, id)",
            ),
            (
                "ix_orders_status_created",
                "CREATE INDEX ix_orders_status_created "
                "ON orders (status, created_at)",
            ),
            (
                "ix_orders_cancelled_by_time",
                "CREATE INDEX ix_orders_cancelled_by_time "
                "ON orders (cancelled_by, cancelled_at)",
            ),
            (
                "ix_orders_auto_complete",
                "CREATE INDEX ix_orders_auto_complete "
                "ON orders (status, received_at)",
            ),
            (
                "ix_orders_auto_receive",
                "CREATE INDEX ix_orders_auto_receive "
                "ON orders (status, auto_receive_at)",
            ),
        ]
        for index_name, ddl in order_indexes:
            if not await _index_exists(connection, "orders", index_name):
                await connection.execute(text(ddl))
                changes.append(f"orders.{index_name}")

        # 4. 商品列表 / 推荐 / 我的商品相关索引
        if not await _index_exists(connection, "products", "ix_products_list"):
            await connection.execute(
                text(
                    "CREATE INDEX ix_products_list "
                    "ON products (status, review_status, created_at, id)"
                )
            )
            changes.append("products.ix_products_list")

        if not await _index_exists(
            connection, "products", "ix_products_seller_created"
        ):
            await connection.execute(
                text(
                    "CREATE INDEX ix_products_seller_created "
                    "ON products (seller_id, created_at)"
                )
            )
            changes.append("products.ix_products_seller_created")

        # ix_products_ranked_list 依赖 rank_score 列；rank_score 由
        # migrations/product_rank_score.sql 或新版 schema.sql 负责，这里
        # 仅在列已存在时补索引，避免旧库缺少 rank_score 时启动报错。
        if await _column_exists(connection, "products", "rank_score"):
            if not await _index_exists(
                connection, "products", "ix_products_ranked_list"
            ):
                await connection.execute(
                    text(
                        "CREATE INDEX ix_products_ranked_list "
                        "ON products (status, review_status, rank_score, id)"
                    )
                )
                changes.append("products.ix_products_ranked_list")
        else:
            logger.warning(
                "products.rank_score 列不存在，跳过 ix_products_ranked_list；"
                "请执行 migrations/product_rank_score.sql"
            )

        # 5. 订单取消人外键（放在索引之后，复用 ix_orders_cancelled_by_time）
        if not await _foreign_key_exists(
            connection, "orders", "fk_orders_cancelled_by"
        ):
            await connection.execute(
                text(
                    "ALTER TABLE orders ADD CONSTRAINT fk_orders_cancelled_by "
                    "FOREIGN KEY (cancelled_by) REFERENCES users (id)"
                )
            )
            changes.append("fk_orders_cancelled_by")

    if changes:
        logger.info("数据库加固结构已自动补齐: %s", ", ".join(changes))
    else:
        logger.info("数据库加固结构检查完成，无需变更")
    return changes
