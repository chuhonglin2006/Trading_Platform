"""生成用户登录token"""
import os
import secrets
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from dotenv import load_dotenv
from fastapi import HTTPException, status
from jose import jwt,JWTError, ExpiredSignatureError

from tools.logger import get_logger

logger = get_logger(__name__, "python")

key_env_path = Path(__file__).resolve().parent.parent / "keys.env"
load_dotenv(key_env_path)
SECRET_KEY = os.getenv('SECRET_KEY', '')
ALGORITHM = os.getenv('ALGORITHM', '')
ACCESS_TOKEN_EXPIRE_MINUTES = 60
REFRESH_TOKEN_EXPIRE_DAYS = 30  # refresh token 有效期 每次刷新都会重新计时
MAX_USER_SESSIONS = 20  # 每个用户最多保留的 refresh token 数量
SESSION_VERSION_TTL_SECONDS = REFRESH_TOKEN_EXPIRE_DAYS * 86400 + 86400
REVOKED_ACCESS_TOKEN_PREFIX = "revoked:access:"


# 启动时检查配置 缺失或太弱就直接报错退出
ALLOWED_ALGORITHMS = {"HS256", "HS384", "HS512"}
if len(SECRET_KEY.strip()) < 32:
    raise RuntimeError("SECRET_KEY 缺失或太短")
if ALGORITHM not in ALLOWED_ALGORITHMS:
    raise RuntimeError(f"ALGORITHM 必须是 {sorted(ALLOWED_ALGORITHMS)} 之一")


def create_token(data:dict) -> str:
    """
    生成用户登录时的token
    :param data:登录时的数据
    :return:token
    """
    to_encode = data.copy()
    expire = datetime.now(UTC) + timedelta(minutes = ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=str(ALGORITHM))

def decode_token(token:str) -> dict[str, Any]:
    """
    解码token
    :param token:token
    :return:解码后的数据
    """
    try:
        payload = jwt.decode(token,SECRET_KEY,algorithms = [ALGORITHM])
        return payload
    except ExpiredSignatureError:
        logger.info("Token已过期")
        raise HTTPException(status_code = status.HTTP_401_UNAUTHORIZED,  # noqa: B904
                            detail='token无效或已过期')
    except JWTError:
        logger.warning("Token无效")
        raise HTTPException(status_code = status.HTTP_401_UNAUTHORIZED,  # noqa: B904
                            detail='token无效或已过期')


def refresh_key(token: str) -> str:
    """refresh token 在 Redis 里的 key"""
    return f"refresh:{token}"


async def create_refresh_token(redis, user_id: int) -> str:
    """
    生成长期有效的 refresh token 并存入 Redis
    :param redis: Redis
    :param user_id: 用户id
    :return: refresh token
    """
    token = secrets.token_urlsafe(48)
    version = await get_session_version(redis, user_id)
    await redis.set(
        refresh_key(token),
        f"{user_id}:{version}",
        ex=REFRESH_TOKEN_EXPIRE_DAYS * 86400
    )
    await _remember_refresh_token(redis, user_id, token)
    return token


# =========================
# 会话撤销（refresh token 索引 + access token 版本）
# =========================

def user_sessions_key(user_id: int) -> str:
    """用户所有有效 refresh token 的集合（ZSET，score 为过期时间戳）"""
    return f"user_sessions:{user_id}"


def user_session_version_key(user_id: int) -> str:
    """用户会话版本号；递增后旧 access token 全部失效"""
    return f"user_session_version:{user_id}"


def revoked_access_token_key(jti: str) -> str:
    """已注销 access token 的黑名单 key（TTL 覆盖剩余有效期）"""
    return f"{REVOKED_ACCESS_TOKEN_PREFIX}{jti}"


async def get_session_version(redis, user_id: int) -> int:
    raw = await redis.get(user_session_version_key(user_id))
    try:
        return int(raw or 0)
    except (TypeError, ValueError):
        return 0


async def bump_session_version(redis, user_id: int) -> int:
    key = user_session_version_key(user_id)
    version = int(await redis.incr(key))
    await redis.expire(key, SESSION_VERSION_TTL_SECONDS)
    return version


def _parse_refresh_value(raw) -> tuple[int, int, str | None] | None:
    """兼容旧值（纯 user_id / user_id:session_version）和新值（user_id:session_version:jti）"""
    if raw is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode()
    text = str(raw)
    try:
        parts = text.split(":", 2)
        if len(parts) == 1:
            return int(parts[0]), 0, None
        if len(parts) == 2:
            return int(parts[0]), int(parts[1]), None
        return int(parts[0]), int(parts[1]), parts[2] or None
    except (TypeError, ValueError):
        return None


async def _remember_refresh_token(redis, user_id: int, token: str) -> None:
    """登记 refresh token，并清理过期/超出上限的会话，避免集合无限增长"""
    now = time.time()
    expires_at = now + REFRESH_TOKEN_EXPIRE_DAYS * 86400
    key = user_sessions_key(user_id)
    await redis.zremrangebyscore(key, 0, now)
    await redis.zadd(key, {token: expires_at})
    await redis.expire(key, SESSION_VERSION_TTL_SECONDS)
    overflow = int(await redis.zcard(key)) - MAX_USER_SESSIONS
    if overflow > 0:
        old_tokens = await redis.zrange(key, 0, overflow - 1)
        if old_tokens:
            pipe = redis.pipeline()
            pipe.zrem(key, *old_tokens)
            for old_token in old_tokens:
                old_token = old_token.decode() if isinstance(old_token, bytes) else str(old_token)
                pipe.delete(refresh_key(old_token))
            await pipe.execute()


async def create_user_tokens(redis, user_id: int) -> dict[str, str]:
    """一次签发带会话版本的 access token 和 refresh token"""
    version = await get_session_version(redis, user_id)
    # jti 让单个 access token 可在退出登录时立即拉黑，而不影响该用户的其他设备。
    jti = secrets.token_urlsafe(18)
    access_token = create_token({"user_id": user_id, "sv": version, "jti": jti})
    refresh_token = secrets.token_urlsafe(48)
    await redis.set(
        refresh_key(refresh_token),
        f"{user_id}:{version}:{jti}",
        ex=REFRESH_TOKEN_EXPIRE_DAYS * 86400
    )
    await _remember_refresh_token(redis, user_id, refresh_token)
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
    }


async def is_token_session_valid(redis, payload: dict[str, Any]) -> bool:
    """校验 access token 的会话版本，以及是否已被退出登录拉黑"""
    user_id = payload.get("user_id")
    if not isinstance(user_id, int):
        return False
    token_version = payload.get("sv", 0)
    if not isinstance(token_version, int):
        return False
    if token_version != await get_session_version(redis, user_id):
        return False
    jti = payload.get("jti")
    if jti and await redis.exists(revoked_access_token_key(str(jti))):
        return False
    return True


async def revoke_all_user_sessions(redis, user_id: int) -> int:
    """让该用户所有已签发的 access token 和 refresh token 立即失效"""
    version = await bump_session_version(redis, user_id)
    key = user_sessions_key(user_id)
    tokens = await redis.zrange(key, 0, -1)
    if tokens:
        pipe = redis.pipeline()
        for token in tokens:
            token = token.decode() if isinstance(token, bytes) else str(token)
            pipe.delete(refresh_key(token))
        pipe.delete(key)
        await pipe.execute()
    else:
        await redis.delete(key)
    return version


async def consume_refresh_token(redis, refresh_token: str) -> tuple[int, int, str | None] | None:
    """原子读取并删除 refresh token，返回 (user_id, session_version, access_jti)"""
    key = refresh_key(refresh_token)
    raw = await redis.eval(
        "local v = redis.call('GET', KEYS[1]); "
        "if v then redis.call('DEL', KEYS[1]) end; "
        "return v",
        1,
        key,
    )
    parsed = _parse_refresh_value(raw)
    if parsed is not None:
        await redis.zrem(user_sessions_key(parsed[0]), refresh_token)
    return parsed


async def revoke_refresh_session(redis, refresh_token: str) -> None:
    """退出登录：删除单个 refresh token，并拉黑与它配对的 access token"""
    key = refresh_key(refresh_token)
    raw = await redis.get(key)
    await redis.delete(key)
    parsed = _parse_refresh_value(raw)
    if parsed is not None:
        await redis.zrem(user_sessions_key(parsed[0]), refresh_token)
        jti = parsed[2]
        if jti:
            # access token 最长存活 ACCESS_TOKEN_EXPIRE_MINUTES 分钟，
            # 黑名单 TTL 覆盖它即可，不会无限增长。
            await redis.set(
                revoked_access_token_key(jti),
                "1",
                ex=ACCESS_TOKEN_EXPIRE_MINUTES * 60 + 60,
            )
