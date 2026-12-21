"""
管理员登录防暴力破解
同一个 IP / 同一个管理员账号分别计数，失败达到阈值后进入渐进冷却：
5 次失败冷却 2 分钟，7 次冷却 10 分钟，9 次起冷却 15 分钟。
冷却到期后允许再尝试；成功登录清零，Redis 不可用时拒绝登录。
"""

import hashlib
from fastapi import HTTPException, status
from tools.logger import get_logger
logger = get_logger(__name__, "redis")

WINDOW_SECONDS = 15 * 60
MAX_FAILS_PER_IP = 10
MAX_FAILS_PER_ACCOUNT = 10
# 渐进冷却：5 次失败先等 2 分钟，7 次等 10 分钟，9 次起等 15 分钟。
# 这样既不会在 5 次失败时直接锁满 15 分钟，也让自动爆破的速率大幅下降。
COOLDOWN_STEPS = ((9, 15 * 60), (7, 10 * 60), (5, 2 * 60))


def _ip_key(ip: str) -> str:
    return f"admin:login:fail:ip:{ip}"


def _account_key(username: str) -> str:
    # 账号名先做哈希再放进 key，避免特殊字符和过长的 key
    digest = hashlib.sha256(username.strip().lower().encode("utf-8")).hexdigest()
    return f"admin:login:fail:user:{digest[:32]}"


def _ip_cooldown_key(ip: str) -> str:
    return f"admin:login:cooldown:ip:{ip}"


def _account_cooldown_key(username: str) -> str:
    digest = hashlib.sha256(username.strip().lower().encode("utf-8")).hexdigest()
    return f"admin:login:cooldown:user:{digest[:32]}"


async def ensure_admin_login_allowed(redis, ip: str, username: str) -> None:
    """
    登录前调用：被锁定时直接抛 429，不会再去查数据库、也不会计算 bcrypt
    Redis 异常时抛 503
    """
    keys = [_ip_key(ip), _account_key(username)]
    cooldown_keys = [_ip_cooldown_key(ip), _account_cooldown_key(username)]
    retry_after: int | None = None

    try:
        cooldowns = await redis.mget(cooldown_keys)
        for key, raw in zip(cooldown_keys, cooldowns):
            if raw is not None:
                retry_after = max(retry_after or 0, await redis.ttl(key), 1)

    except Exception:
        logger.exception("管理员登录限流检查失败，拒绝本次登录 ip=%s", ip)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="登录服务暂时不可用，请稍后重试",
        )

    if retry_after is not None:
        logger.warning("管理员登录被限制 ip=%s retry_after=%s", ip, retry_after)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"登录失败次数过多，请{retry_after}秒后重试",
            headers={"Retry-After": str(retry_after)},
        )


async def record_admin_login_failure(redis, ip: str, username: str) -> None:
    """登录失败后调用：IP 和账号两个计数各加 1。记录出错不影响返回 401。"""
    try:
        pipe = redis.pipeline(transaction=True)
        for key in (_ip_key(ip), _account_key(username)):
            pipe.set(key, 0, nx=True, ex=WINDOW_SECONDS)   # 第一次失败时才设置有效期
            pipe.incr(key)
        results = await pipe.execute()
        top_count = max(int(results[1] or 0), int(results[3] or 0))
        cooldown = 0
        for threshold, seconds in COOLDOWN_STEPS:
            if top_count >= threshold:
                cooldown = seconds
                break
        if cooldown:
            pipe = redis.pipeline(transaction=True)
            pipe.set(_ip_cooldown_key(ip), "1", ex=cooldown)
            pipe.set(_account_cooldown_key(username), "1", ex=cooldown)
            await pipe.execute()
    except Exception:
        logger.exception("记录管理员登录失败次数出错 ip=%s", ip)


async def clear_admin_login_failures(redis, ip: str, username: str) -> None:
    """登录成功后调用：清零。"""
    try:
        await redis.delete(
            _ip_key(ip),
            _account_key(username),
            _ip_cooldown_key(ip),
            _account_cooldown_key(username),
        )
    except Exception:
        logger.exception("清除管理员登录失败计数出错 ip=%s", ip)
