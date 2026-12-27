"""定时刷新商品排序分中的新鲜度分。"""
import asyncio
import uuid

from tools.logger import get_logger
from tools.product_rank import (
    RANK_REFRESH_INTERVAL_SECONDS,
    refresh_all_product_ranks,
)

logger = get_logger(__name__, "python")

RANK_LOCK_KEY = "product:rank:refresh_lock"
# 执行期间的锁有效期，每批续期一次；进程崩溃后锁会自动过期
RANK_LOCK_TTL_SECONDS = 120

# 只有锁仍属于自己时才续期 / 删除
_EXTEND_LOCK_LUA = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('expire', KEYS[1], ARGV[2])
end
return 0
"""
_RELEASE_LOCK_LUA = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
"""


async def refresh_ranks_once(redis) -> int | None:
    """多实例下每个周期只有一个实例刷新；没抢到锁返回 None。"""
    from crud.produces import invalidate_ranked_product_caches

    token = uuid.uuid4().hex
    if not await redis.set(RANK_LOCK_KEY, token, nx=True, ex=RANK_LOCK_TTL_SECONDS):
        return None

    async def extend(ttl: int = RANK_LOCK_TTL_SECONDS) -> None:
        if not await redis.eval(_EXTEND_LOCK_LUA, 1, RANK_LOCK_KEY, token, ttl):
            raise RuntimeError("排序分刷新锁已丢失，停止本轮刷新")

    done = False
    try:
        updated = await refresh_all_product_ranks(on_batch=extend)
        if updated:
            await invalidate_ranked_product_caches(redis)
        # 成功后保留锁作为冷却期，避免另一个实例紧接着再刷一遍
        await extend(RANK_REFRESH_INTERVAL_SECONDS - 10)
        done = True
        return updated
    finally:
        if not done:
            await redis.eval(_RELEASE_LOCK_LUA, 1, RANK_LOCK_KEY, token)


async def product_rank_refresh_loop(redis) -> None:
    """定期重算新鲜度分，并让排名列表缓存失效。"""
    while True:
        try:
            updated = await refresh_ranks_once(redis)
            if updated:
                logger.info("商品排序分新鲜度刷新完成 updated=%s", updated)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("商品排序分新鲜度刷新失败")
        await asyncio.sleep(RANK_REFRESH_INTERVAL_SECONDS)