"""定时刷新商品排序分中的新鲜度分。"""
import asyncio

from tools.logger import get_logger
from tools.product_rank import (
    RANK_REFRESH_INTERVAL_SECONDS,
    refresh_all_product_ranks,
)

logger = get_logger(__name__, "python")


async def product_rank_refresh_loop(redis) -> None:
    """定期重算新鲜度分，并让排名列表缓存失效。"""
    from crud.produces import invalidate_ranked_product_caches

    while True:
        try:
            updated = await refresh_all_product_ranks()
            if updated:
                await invalidate_ranked_product_caches(redis)
                logger.info("商品排序分新鲜度刷新完成 updated=%s", updated)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("商品排序分新鲜度刷新失败")
        await asyncio.sleep(RANK_REFRESH_INTERVAL_SECONDS)
