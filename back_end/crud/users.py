"""用户接口函数"""
import asyncio
import json
import random
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime
from threading import Lock
from typing import Any
from cachetools import TTLCache
from database.mysql_config import async_session_maker
from database.redis_config import get_redis
from fastapi import Depends, Header, HTTPException, status, BackgroundTasks
from fastapi.encoders import jsonable_encoder
from modles.user import User
from modles.user_device import UserDevice
from modles.student_verifications import StudentVerification
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from tools.check_student_id import check_student_id
from tools.create_token import (
    consume_refresh_token,
    create_user_tokens,
    decode_token,
    get_session_version,
    is_token_session_valid,
    refresh_key,
    revoke_all_user_sessions,
    revoke_refresh_session,
    user_sessions_key,
)
from tools.email import send_email
from tools.email_hash import hash_email
from tools.image_storage import delete_avatar_file, save_avatar
from tools.ip_region import get_ip_city
from tools.logger import get_logger
from tools.password_hash import DUMMY_HASH, check_password_async, password_hash_async
from tools.warm_up_cache import normalize_username, user_name_bloom

logger = get_logger(__name__, "redis")
app_logger = get_logger(__name__, "python")


_LOGIN_MAX_FAILURES = 5
_LOGIN_WINDOW_SECONDS = 900
_LOGIN_IP_MAX_FAILURES = 30
_LOGIN_IP_WINDOW_SECONDS = 900
# 渐进式冷却：连续失败越多，下一次可尝试前的等待越久。
# 第一次触发在 5 次（60 秒），避免旧逻辑下 5 次失败直接锁满 5 分钟被用于定向 DoS；
# 同时整体猜测速率比原先 5 次/5 分钟更低。
_LOGIN_COOLDOWN_STEPS = ((9, 900), (7, 180), (5, 60))
_login_failures: dict[str, deque[float]] = defaultdict(deque)
_login_lock = Lock()

# 新设备登录验证
_DEVICE_TICKET_PREFIX = "login:device:ticket:"
_DEVICE_CODE_PREFIX = "login:device:code:"
_DEVICE_FAIL_PREFIX = "login:device:fail:"
_DEVICE_COOLDOWN_PREFIX = "login:device:cooldown:"
_DEVICE_IP_PREFIX = "login:device:ip:"
_DEVICE_TICKET_TTL = 300
_DEVICE_CODE_TTL = 300
_DEVICE_MAX_FAILURES = 5
_DEVICE_CODE_COOLDOWN = 60


# 用户本地缓存
user_local_cache = TTLCache(maxsize=2000, ttl=10)


def user_cache_key(user_id:int) -> str:
    """ 生成用户缓存key """
    return f"user:info:v4:{user_id}"

def _login_fail_key(login_ip: str, user_email: str) -> str:
    email_id = hash_email((user_email or "").strip().lower())
    return f"ratelimit:login:{(login_ip or 'unknown').strip()}:{email_id}"


def _login_cooldown_key(login_ip: str, user_email: str) -> str:
    email_id = hash_email((user_email or "").strip().lower())
    return f"ratelimit:login:cooldown:{(login_ip or 'unknown').strip()}:{email_id}"


def _login_ip_fail_key(login_ip: str) -> str:
    return f"ratelimit:login:ip:{(login_ip or 'unknown').strip()}"


async def _check_login_rate(redis, login_ip: str, user_email: str) -> None:
    """ 登录前检查：IP 维度防撞库 + IP+账号维度渐进冷却 """
    ip_key = _login_ip_fail_key(login_ip)
    try:
        raw_ip = await redis.get(ip_key)
        if raw_ip is not None and int(raw_ip) >= _LOGIN_IP_MAX_FAILURES:
            retry_after = max(await redis.ttl(ip_key), 1)
            logger.warning(
                "同一 IP 登录失败次数达到上限 ip=%s retry_after=%s",
                login_ip,
                retry_after
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"登录失败次数过多，请 {retry_after} 秒后再试",
                headers={"Retry-After": str(retry_after)}
            )
    except HTTPException:
        raise
    except Exception:
        logger.exception("登录 IP 限流读取失败，本次请求放行 ip=%s", login_ip)

    key = _login_fail_key(login_ip, user_email)
    cooldown_key = _login_cooldown_key(login_ip, user_email)
    try:
        cooldown_ttl = await redis.ttl(cooldown_key)
        if cooldown_ttl > 0:
            retry_after = max(cooldown_ttl, 1)
            logger.warning(
                "登录冷却中 ip=%s retry_after=%s",
                login_ip,
                retry_after
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"登录失败次数过多，请 {retry_after} 秒后再试",
                headers={"Retry-After": str(retry_after)}
            )
    except HTTPException:
        raise
    except Exception:
        logger.exception(
            "登录限流读取失败，本次请求放行 ip=%s",
            login_ip
        )

async def _record_login_failure(redis, login_ip: str, user_email: str) -> None:
    key = _login_fail_key(login_ip, user_email)
    cooldown_key = _login_cooldown_key(login_ip, user_email)
    ip_key = _login_ip_fail_key(login_ip)
    try:
        pipe = redis.pipeline(transaction=True)
        pipe.incr(key)
        pipe.ttl(key)
        pipe.set(ip_key, 0, nx=True, ex=_LOGIN_IP_WINDOW_SECONDS)
        pipe.incr(ip_key)
        count, ttl, _ip_created, _ip_count = await pipe.execute()
        if count == 1 or ttl == -1:           # 首次失败 或 key 没有过期时间
            await redis.expire(key, _LOGIN_WINDOW_SECONDS)
        cooldown = 0
        for threshold, seconds in _LOGIN_COOLDOWN_STEPS:
            if count >= threshold:
                cooldown = seconds
                break
        if cooldown:
            await redis.set(cooldown_key, "1", ex=cooldown)
    except Exception:
        logger.exception("记录登录失败次数出错 ip=%s", login_ip)

async def _clear_login_failures(redis, login_ip: str, user_email: str) -> None:
    try:
        await redis.delete(
            _login_fail_key(login_ip, user_email),
            _login_cooldown_key(login_ip, user_email),
        )
    except Exception:
        logger.exception("清除登录失败记录出错 ip=%s", login_ip)

def _send_reset_mail(user_email: str, code: str, client_ip: str = "") -> None:
    """放在后台线程里发送，失败只记日志，不影响接口响应时间"""
    try:
        send_email(
            user_email,
            f"你正在重置密码，验证码为{code}，5分钟内有效。"
            f"如果不是你本人操作，请忽略这封邮件，并及时检查账号安全。",
            subject="二手交易网站 - 重置密码",
        )
    except Exception as exc:
        app_logger.info(
            "发送验证码错误 原因=%s ip=%s time=%s",
            getattr(exc, "original_error", str(exc)),
            client_ip or "unknown",
            datetime.now().isoformat(timespec="seconds")
        )

async def invalidate_user(redis, user_id: int) -> None:
    """用户状态、信用分等变化后删除用户缓存"""
    user_local_cache.pop(user_id, None)
    try:
        await redis.delete(user_cache_key(user_id))
    except Exception:
        logger.exception("用户缓存删除失败 user_id=%s", user_id)


async def has_approved_verification(session, user_id: int) -> bool:
    """是否已通过本校学生认证（以 student_verifications 中 approved 记录为准）。"""
    approved_id = await session.scalar(
        select(StudentVerification.id)
        .where(
            StudentVerification.user_id == user_id,
            StudentVerification.status == "approved",
        )
        .limit(1)
    )
    return approved_id is not None


async def mark_user_online(redis, user_id: int) -> None:
    """记录登录用户的在线心跳，后台概览按 5 分钟窗口统计在线人数。"""
    try:
        now = time.time()
        await redis.zadd("stats:online:users", {str(user_id): now})
        await redis.zremrangebyscore("stats:online:users", 0, now - 300)
    except Exception:
        logger.exception("在线状态写入失败 user_id=%s", user_id)


async def set_user_avatar(redis, user_id: int, file) -> dict[str, Any]:
    """保存并更新当前用户头像，返回新的头像地址。"""
    avatar_url = await save_avatar(file)
    old_avatar = None
    async with async_session_maker() as session:
        user = await session.scalar(select(User).where(User.id == user_id))
        if user is None:
            await delete_avatar_file(avatar_url)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="用户不存在"
            )
        old_avatar = user.avatar_url
        user.avatar_url = avatar_url
        await session.commit()

    if old_avatar and old_avatar != avatar_url:
        await delete_avatar_file(old_avatar)

    await invalidate_user(redis, user_id)
    app_logger.info("用户头像更新 user_id=%s", user_id)
    return {
        "code": 200,
        "message": "头像上传成功",
        "data": {"avatar_url": avatar_url},
    }


async def remove_user_avatar(redis, user_id: int) -> dict[str, Any]:
    """清空当前用户头像并删除旧文件。"""
    old_avatar = None
    async with async_session_maker() as session:
        user = await session.scalar(select(User).where(User.id == user_id))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="用户不存在"
            )
        old_avatar = user.avatar_url
        user.avatar_url = None
        await session.commit()

    if old_avatar:
        await delete_avatar_file(old_avatar)

    await invalidate_user(redis, user_id)
    app_logger.info("用户头像移除 user_id=%s", user_id)
    return {
        "code": 200,
        "message": "头像已移除",
        "data": {"avatar_url": None},
    }

async def load_user_from_mysql(redis,user_id:int) -> dict | None:
    """ 从MySQL中查询用户信息 """
    async with async_session_maker() as session:
        user = await session.scalar(select(User).where(
            User.id == user_id
        ))
        if user is None:
            return None
        ip_province = await get_ip_city(
            redis,
            user.last_login_ip or user.register_ip
        )
        return {
            "id": user.id,
            "username": user.username,
            "studentId": user.student_id,
            "campus": user.campus,
            "avatar_url": user.avatar_url,
            "score": user.credit_score,
            "ip_province": ip_province,
            "status": user.status,
            "is_verified": await has_approved_verification(session, user.id),
        }

async def get_user_cached(redis,user_id:int) -> dict | None:
    """ 从缓存中获取用户信息 本地缓存 -> Redis -> MySQL """
    # 本地缓存
    data = user_local_cache.get(user_id)
    if data is not None:
        return data

    # Redis
    try:
        cached = await redis.get(user_cache_key(user_id))
        if cached is not None:
            if cached in ("null",b"null"):
                return None
            data = json.loads(cached)
            # 旧版缓存的用户信息没有认证字段，按过期处理，回源 MySQL 重新组装
            if "ip_province" not in data or "is_verified" not in data:
                data = None
                await redis.delete(user_cache_key(user_id))
            if data is not None:
                user_local_cache[user_id] = data
                return data
    except Exception:
        logger.exception("用户缓存读取失败 user_id=%s", user_id)

    # MySQL
    data = await load_user_from_mysql(redis,user_id)

    # 写入Redis
    try:
        await redis.set(user_cache_key(user_id),
            json.dumps(jsonable_encoder(data)) if data else "null",
            ex=60 + random.randint(0, 15) if data else 30,
        )
    except Exception:
        logger.exception("用户缓存写入失败 user_id=%s", user_id)

    if data:
        user_local_cache[user_id] = data
    return data

async def _count_register_failure(redis, code_key: str, fail_key: str) -> None:
    """验证码错误或注册信息冲突都计一次失败，累计 5 次作废验证码"""
    failures = await redis.incr(fail_key)
    if failures == 1 or await redis.ttl(fail_key) == -1:
        await redis.expire(fail_key, 300)
    if failures >= 5:
        await redis.delete(code_key, fail_key)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="验证码错误次数过多,请重新获取"
        )


def normalize_device_fingerprint(value: str | None) -> str:
    """校验前端传来的设备指纹哈希。"""
    fingerprint = (value or "").strip()
    if not fingerprint:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="缺少设备指纹，请更新客户端后重试"
        )
    if len(fingerprint) < 8 or len(fingerprint) > 128:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="设备指纹格式不正确"
        )
    return fingerprint


def mask_email(email: str) -> str:
    """邮箱打码，避免在登录响应里泄露完整邮箱。"""
    email = (email or "").strip()
    if "@" not in email:
        return "***"
    name, domain = email.split("@", 1)
    if len(name) <= 1:
        masked = "*"
    elif len(name) == 2:
        masked = name[0] + "*"
    else:
        masked = name[0] + "***" + name[-1]
    return f"{masked}@{domain}"


def clean_device_name(device_name: str | None) -> str | None:
    name = (device_name or "").strip()
    return name[:100] if name else None


async def trust_device(
    session,
    user_id: int,
    fingerprint: str,
    device_name: str | None = None,
    user_agent: str | None = None,
    ip: str | None = None
) -> UserDevice:
    """把设备标记为已信任；已存在则更新最近使用信息。"""
    now = datetime.now()
    device = await session.scalar(
        select(UserDevice).where(
            UserDevice.user_id == user_id,
            UserDevice.fingerprint == fingerprint
        )
    )
    if device is None:
        device = UserDevice(
            user_id=user_id,
            fingerprint=fingerprint,
            device_name=clean_device_name(device_name),
            user_agent=(user_agent or "")[:255] or None,
            last_ip=ip,
            trusted=True,
            last_seen_at=now,
        )
        session.add(device)
    else:
        device.trusted = True
        device.last_seen_at = now
        device.last_ip = ip
        if device_name:
            device.device_name = clean_device_name(device_name)
        if user_agent:
            device.user_agent = (user_agent or "")[:255]
    return device


async def _build_login_result(redis, user: User, ip: str | None) -> dict[str, Any]:
    """登录成功后的统一返回。"""
    ip_province = await get_ip_city(
        redis, ip or user.last_login_ip or user.register_ip
    )
    async with async_session_maker() as session:
        is_verified = await has_approved_verification(session, user.id)
    tokens = await create_user_tokens(redis, user.id)
    return {
        "access_token": tokens["access_token"],
        "refresh_token": tokens["refresh_token"],
        "user": {
            "id": user.id,
            "username": user.username,
            "studentId": user.student_id,
            "campus": user.campus,
            "avatar_url": user.avatar_url,
            "score": user.credit_score,
            "ipProvince": ip_province,
            "isVerified": is_verified,
        },
    }


async def _load_device_ticket(redis, verify_ticket: str) -> tuple[str, dict[str, Any]]:
    ticket = (verify_ticket or "").strip()
    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="验证已过期，请重新登录"
        )
    raw = await redis.get(_DEVICE_TICKET_PREFIX + ticket)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="验证已过期，请重新登录"
        )
    try:
        payload = json.loads(raw)
        user_id = int(payload["user_id"])
        fingerprint = str(payload["fingerprint"])
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="验证已过期，请重新登录"
        )
    return ticket, {
        "user_id": user_id,
        "fingerprint": fingerprint,
        "device_name": payload.get("device_name"),
        "user_agent": payload.get("user_agent"),
    }


async def _count_device_verify_failure(redis, user_id: int, ticket: str) -> None:
    fail_key = f"{_DEVICE_FAIL_PREFIX}{user_id}"
    failures = await redis.incr(fail_key)
    if failures == 1 or await redis.ttl(fail_key) == -1:
        await redis.expire(fail_key, _DEVICE_TICKET_TTL)
    if failures >= _DEVICE_MAX_FAILURES:
        await redis.delete(
            f"{_DEVICE_CODE_PREFIX}{user_id}",
            _DEVICE_TICKET_PREFIX + ticket,
            fail_key,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="验证码错误次数过多，请重新登录"
        )


async def request_device_login_code(
    redis,
    verify_ticket: str,
    email: str,
    ip: str
) -> dict[str, Any]:
    """新设备登录：向用户输入且匹配的注册邮箱发送验证码。"""
    ticket, payload = await _load_device_ticket(redis, verify_ticket)
    user_id = payload["user_id"]

    async with async_session_maker() as session:
        user = await session.scalar(select(User).where(User.id == user_id))

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="验证已过期，请重新登录"
        )
    if user.status == "banned":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账户已被封禁"
        )

    email = (email or "").strip().lower()
    if not email or email != (user.email or "").strip().lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="邮箱与当前账号不匹配"
        )

    cooldown_key = f"{_DEVICE_COOLDOWN_PREFIX}{user_id}"
    if not await redis.set(cooldown_key, 1, ex=_DEVICE_CODE_COOLDOWN, nx=True):
        ttl = await redis.ttl(cooldown_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"请{max(int(ttl or 0), 1)}秒后重试"
        )

    ip_key = f"{_DEVICE_IP_PREFIX}{ip or 'unknown'}"
    count = await redis.incr(ip_key)
    if count == 1 or await redis.ttl(ip_key) == -1:
        await redis.expire(ip_key, 1800)
    if count > 20:
        await redis.delete(cooldown_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="请求过于频繁，请稍后重试"
        )

    code = str(secrets.randbelow(900000) + 100000)
    code_key = f"{_DEVICE_CODE_PREFIX}{user_id}"
    await redis.set(code_key, code, ex=_DEVICE_CODE_TTL)
    await redis.delete(f"{_DEVICE_FAIL_PREFIX}{user_id}")

    try:
        await asyncio.to_thread(
            send_email,
            user.email,
            f"你正在新设备上登录，验证码为{code}，5分钟内有效。"
            f"如果不是你本人操作，请立即修改密码。",
            subject="二手交易网站 - 新设备登录验证",
        )
    except Exception as exc:
        await redis.delete(code_key, cooldown_key)
        app_logger.info(
            "发送验证码错误 原因=%s ip=%s time=%s",
            getattr(exc, "original_error", str(exc)),
            ip or "unknown",
            datetime.now().isoformat(timespec="seconds")
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="验证码邮件发送失败，请稍后重试"
        )

    app_logger.info("新设备登录验证码已发送 user_id=%s ticket=%s", user_id, ticket[:8])
    return {
        "code": 200,
        "message": "验证码已发送到注册邮箱",
        "data": {"masked_email": mask_email(user.email)},
    }


async def verify_device_login(
    redis,
    verify_ticket: str,
    email: str,
    code: str,
    ip: str
) -> dict[str, Any]:
    """校验新设备邮箱验证码，通过后信任该设备并签发 token。"""
    ticket, payload = await _load_device_ticket(redis, verify_ticket)
    user_id = payload["user_id"]
    fingerprint = payload["fingerprint"]
    email = (email or "").strip().lower()
    code = (code or "").strip()

    async with async_session_maker() as session:
        user = await session.scalar(select(User).where(User.id == user_id))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="验证已过期，请重新登录"
            )
        if user.status == "banned":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="账户已被封禁"
            )
        if email != (user.email or "").strip().lower():
            await _count_device_verify_failure(redis, user_id, ticket)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="邮箱或验证码错误"
            )

        code_key = f"{_DEVICE_CODE_PREFIX}{user_id}"
        saved = await redis.get(code_key)
        if saved is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="验证码不存在或已过期"
            )
        if not secrets.compare_digest(
            str(saved).encode("utf-8"), code.encode("utf-8")
        ):
            await _count_device_verify_failure(redis, user_id, ticket)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="验证码错误"
            )

        await trust_device(
            session,
            user_id,
            fingerprint,
            payload.get("device_name"),
            payload.get("user_agent"),
            ip,
        )
        user.last_device_fingerprint = fingerprint
        user.last_login_at = datetime.now()
        user.last_login_ip = ip
        await session.commit()
        result = await _build_login_result(redis, user, ip)

    await redis.delete(
        code_key,
        f"{_DEVICE_FAIL_PREFIX}{user_id}",
        f"{_DEVICE_COOLDOWN_PREFIX}{user_id}",
        _DEVICE_TICKET_PREFIX + ticket,
    )
    await invalidate_user(redis, user_id)
    app_logger.info(
        "新设备验证通过 user_id=%s fingerprint=%s ip=%s",
        user_id,
        fingerprint[:12],
        ip,
    )
    return result


async def list_user_devices(redis, user_id: int) -> dict[str, Any]:
    """当前用户已信任设备列表。"""
    async with async_session_maker() as session:
        devices = (
            await session.execute(
                select(UserDevice)
                .where(
                    UserDevice.user_id == user_id,
                    UserDevice.trusted.is_(True)
                )
                .order_by(
                    UserDevice.last_seen_at.desc(),
                    UserDevice.id.desc()
                )
            )
        ).scalars().all()

    ip_location_cache: dict[str, str] = {}
    device_list = []
    for device in devices:
        last_ip = device.last_ip
        if last_ip not in ip_location_cache:
            ip_location_cache[last_ip] = await get_ip_city(redis, last_ip)
        device_list.append({
            "id": device.id,
            "fingerprint": (
                device.fingerprint[:8] + "…"
                if len(device.fingerprint) > 8
                else device.fingerprint
            ),
            "device_name": device.device_name,
            "last_ip": last_ip,
            "ip_location": ip_location_cache[last_ip],
            "created_at": (
                device.created_at.isoformat()
                if device.created_at else None
            ),
            "last_seen_at": (
                device.last_seen_at.isoformat()
                if device.last_seen_at else None
            ),
        })

    return {
        "code": 200,
        "message": "获取设备列表成功",
        "data": {
            "devices": device_list
        },
    }


async def remove_user_device(redis, user_id: int, device_id: int) -> dict[str, Any]:
    """移除一个已信任设备；下次该设备登录需要重新邮箱验证。"""
    async with async_session_maker() as session, session.begin():
        device = await session.scalar(
            select(UserDevice).where(
                UserDevice.id == device_id,
                UserDevice.user_id == user_id
            ).with_for_update()
        )
        if device is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="设备不存在"
            )
        await session.delete(device)

    app_logger.info("用户移除信任设备 user_id=%s device_id=%s", user_id, device_id)
    return {
        "code": 200,
        "message": "设备已移除",
        "data": {"id": device_id},
    }


async def user_register(redis,username:str,student_id:str,user_email:str,
password:str,email_code:str,register_ip:str = '',
device_fingerprint: str | None = None, device_name: str | None = None,
user_agent: str | None = None) -> dict[Any, Any]:
    """
    用户注册接口
    1.验证学号
    2.查询邮箱是否已经注册
    3.查询最新注册验证码
    4.检查验证码是否存在
    5.检查验证码是否过期
    6.检查验证码是否正确
    7.创建用户
    8.将验证码标记为已使用
    :param redis:Redis连接
    :param student_id:学号
    :param username:用户名
    :param register_ip:注册ip地址
    :param email_code:邮箱验证码
    :param user_email:用户邮箱
    :param password:用户密码
    :return:用户信息
    """
    username = (username or "").strip()
    user_email = (user_email or "").strip().lower()
    if not username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="用户名不能为空")
    if len(username) > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="用户名不能超过50个字符")
    if not user_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="邮箱不能为空")
    if len(user_email) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="邮箱长度不能超过100个字符")
    if not password or len(password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="密码至少需要6位")
    if len(password) > 64:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="密码不能超过64位")
    if not check_student_id(student_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="学号格式错误"
        )

    async with async_session_maker() as session:
        email_id = hash_email(user_email)
        code_key = f"captcha:register:{email_id}"
        fail_key = f"captcha:register:fail:{email_id}"

        # 先校验验证码
        saved_code = await redis.get(code_key)
        if saved_code is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="验证码不存在或已过期"
            )

        input_code = (email_code or "").strip()
        if not secrets.compare_digest(
                saved_code.encode("utf-8"), input_code.encode("utf-8")
        ):
            await _count_register_failure(redis, code_key, fail_key)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="验证码错误"
            )

        # 验证码通过后再查重：只在日志里记录具体字段，对外统一提示
        for column, value in (
                (User.email, user_email),
                (User.username, username),
                (User.student_id, student_id),
        ):
            if await session.scalar(select(User.id).where(column == value)):
                app_logger.info("注册冲突 field=%s ip=%s", column.key, register_ip)
                await _count_register_failure(redis, code_key, fail_key)
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="邮箱、用户名或学号已被注册"
                )
        # 创建用户
        hash_password = await password_hash_async(password)
        user = User(
            username=username,
            email=user_email,
            password_hash=hash_password,
            student_id=student_id,
            register_ip=register_ip
        )
        session.add(user)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="邮箱、用户名或学号已被注册"
            )
        await session.refresh(user)
        fingerprint = (device_fingerprint or "").strip()
        if fingerprint and 8 <= len(fingerprint) <= 128:
            await trust_device(
                session,
                user.id,
                fingerprint,
                device_name,
                user_agent,
                register_ip,
            )
            user.last_device_fingerprint = fingerprint
            await session.commit()
        await redis.delete(code_key, fail_key)
        user_name_bloom.add(normalize_username(username))
        ip_province = await get_ip_city(redis, register_ip)
        app_logger.info(
            "用户注册成功 user_id=%s username=%s",
            user.id,
            user.username
        )

        tokens = await create_user_tokens(redis, user.id)

        return {
            "access_token": tokens["access_token"],
            "refresh_token": tokens["refresh_token"],
            "user": {
                "id": user.id,
                "username": user.username,
                "studentId": user.student_id,
                "campus": user.campus,
                "avatar_url": user.avatar_url,
                "score": user.credit_score,
                "ipProvince": ip_province,
                "isVerified": False
            }
        }

async def user_login(
    redis,
    username: str,
    password: str,
    login_ip: str,
    device_fingerprint: str | None = None,
    device_name: str | None = None,
    user_agent: str | None = None,
) -> dict[str, Any]:
    """
    用户登录接口（按用户名登录，兼容旧客户端仍用邮箱登录）
    1.先按用户名查询用户
    2.若用户不存在则统一返回“用户名或密码错误”
    3.若用户存在则判断是否封禁
    4.校验密码，密码错误返回“用户名或密码错误”
    :param redis: Redis
    :param login_ip:登录ip
    :param username:用户名（或旧客户端的邮箱）
    :param password:密码
    :param device_fingerprint:当前设备指纹
    :param device_name:设备名称
    :param user_agent:浏览器 User-Agent
    :return:用户token,id,用户信息
    """
    login_name = (username or "").strip()
    await _check_login_rate(redis, login_ip, login_name)

    async with async_session_maker() as session:
        user = await session.scalar(select(User).where(User.username == login_name))
        # 兼容旧客户端：输入的其实是邮箱
        if user is None and "@" in login_name:
            user = await session.scalar(
                select(User).where(User.email == login_name.lower())
            )
        if user is None:
            await check_password_async(password, DUMMY_HASH)
            await _record_login_failure(redis, login_ip, login_name)
            app_logger.warning("用户登录失败原因=账号不存在 ip=%s", login_ip)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='用户名或密码错误'
            )
        if user.status == "banned":
            if user.banned_until is None:
                raise HTTPException(
                    status_code=400,
                    detail="账号已被永久封禁"
                )
            if datetime.now() < user.banned_until:
                app_logger.warning(
                    "被封禁用户尝试登录 user_id=%s ip=%s",
                    user.id,
                    login_ip
                )
                raise HTTPException(
                    status_code=400,
                    detail=f"账号已被封禁至 {user.banned_until}"
                )
            user.status = "normal"
            user.banned_until = None
        if not await check_password_async(password, user.password_hash):
            await _record_login_failure(redis, login_ip, login_name)
            app_logger.warning(
                "用户登录失败原因=密码错误 user_id=%s ip=%s",
                user.id,
                login_ip
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='用户名或密码错误'
            )
        await _clear_login_failures(redis, login_ip, login_name)
        fingerprint = normalize_device_fingerprint(device_fingerprint)
        device = await session.scalar(
            select(UserDevice).where(
                UserDevice.user_id == user.id,
                UserDevice.fingerprint == fingerprint
            )
        )
        if device is None or not device.trusted:
            # 保存可能解除的临时封禁状态
            await session.commit()
            ticket = secrets.token_urlsafe(32)
            await redis.set(
                _DEVICE_TICKET_PREFIX + ticket,
                json.dumps(
                    {
                        "user_id": user.id,
                        "fingerprint": fingerprint,
                        "device_name": clean_device_name(device_name),
                        "user_agent": (user_agent or "")[:255] or None,
                    },
                    ensure_ascii=False,
                ),
                ex=_DEVICE_TICKET_TTL,
            )
            app_logger.info(
                "新设备登录需要邮箱验证 user_id=%s ip=%s fingerprint=%s",
                user.id,
                login_ip,
                fingerprint[:12]
            )
            return {
                "code": 202,
                "message": "新设备登录，请验证邮箱",
                "data": {
                    "need_device_verify": True,
                    "verify_ticket": ticket,
                    "masked_email": mask_email(user.email),
                },
            }

        device.last_seen_at = datetime.now()
        device.last_ip = login_ip
        if device_name:
            device.device_name = clean_device_name(device_name)
        if user_agent:
            device.user_agent = (user_agent or "")[:255]
        user.last_device_fingerprint = fingerprint
        user.last_login_at = datetime.now()
        user.last_login_ip = login_ip
        await session.commit()
        ip_province = await get_ip_city(redis, login_ip)
        is_verified = await has_approved_verification(session, user.id)
        await invalidate_user(redis,user.id)
        app_logger.info(
            "用户登录成功 user_id=%s ip=%s",
            user.id,
            login_ip
        )
        tokens = await create_user_tokens(redis, user.id)
        return {
            "access_token": tokens["access_token"],
            "refresh_token": tokens["refresh_token"],
            "user": {
                "id": user.id,
                "username": user.username,
                "studentId": user.student_id,
                "campus": user.campus,
                "avatar_url": user.avatar_url,
                "score": user.credit_score,
                "ipProvince": ip_province,
                "isVerified": is_verified
            }
        }

async def refresh_tokens(redis, refresh_token: str) -> dict[str, str]:
    """
    用 refresh token 换新的 access token
    1.在 Redis 查 refresh token 对应的用户
    2.检查用户存在且未被封禁
    3.旧 refresh token 作废(轮换) 签发新的 access + refresh
    :param redis: Redis
    :param refresh_token: 客户端保存的 refresh token
    :return: 新的 access_token 和 refresh_token
    """
    key = refresh_key(refresh_token)
    parsed = await consume_refresh_token(redis, refresh_token)
    if parsed is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录已过期，请重新登录"
        )
    user_id, token_version, _access_jti = parsed
    if token_version != await get_session_version(redis, user_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录已过期，请重新登录"
        )
    user = await get_user_cached(redis, user_id)
    if user is None or user["status"] == "banned":
        await redis.delete(key)
        await redis.zrem(user_sessions_key(user_id), refresh_token)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录已过期，请重新登录"
        )
    # 轮换: 旧的 refresh token 已在 consume_refresh_token 中原子删除
    return await create_user_tokens(redis, user_id)

async def revoke_refresh_token(redis, refresh_token: str) -> None:
    """退出登录时让 refresh token 立即失效"""
    await revoke_refresh_session(redis, refresh_token)

async def get_user_info(redis = Depends(get_redis),authorization: str | None = Header(default=None)) -> dict[str, Any | None]:
    """
    获取当前用户信息
    1.获取Authorization 请求头
    2.检查Bearer 格式
    3.解码JWT
    4.获取user_id
    5.根据user_id查询数据库
    6.返回最新用户信息
    :param redis: Redis
    :param authorization:授权码
    :return:用户信息
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录"
        )

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="认证头格式错误，应为: Bearer <token>"
        )
    token = authorization.split(" ", 1)[1]
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token不能为空"
        )
    payload  = decode_token(token)
    user_id = payload.get("user_id")
    if not isinstance(user_id, int):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少必要信息"
        )
    if not await is_token_session_valid(redis, payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录已失效，请重新登录"
        )
    user = await get_user_cached(redis,user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    if user["status"] == "banned":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账户已被封禁")
    await mark_user_online(redis, user_id)
    # 重新组装一个新字典 不把缓存里的对象交出去
    return {
        "id": user["id"],
        "username": user["username"],
        "studentId": user["studentId"],
        "campus": user["campus"],
        "avatar_url": user.get("avatar_url") or "",
        "score": user["score"],
        "ipProvince": user.get("ip_province", "未知"),
        "isVerified": bool(user.get("is_verified", False)),
    }

async def get_optional_user_info(redis = Depends(get_redis),authorization:str | None = Header(default=None)) -> dict[str, Any] | None:
    """
    可选登录信息

    用于既允许游客访问、又需要识别登录用户的接口。
    未携带 token、token 无效或账户不可用时返回 None,
    由调用方按游客身份处理,不抛出异常。
    :param redis: Redis
    :param authorization:授权码
    :return:用户信息或None
    """
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    try:
        payload = decode_token(token)
    except HTTPException:
        return None
    user_id = payload.get("user_id")
    if not isinstance(user_id, int):
        return None
    if not await is_token_session_valid(redis, payload):
        return None
    user = await get_user_cached(redis, user_id)
    if user is None or user["status"] == "banned":
        return None
    await mark_user_online(redis, user_id)
    return {
        "id": user["id"],
        "username": user["username"],
        "studentId": user["studentId"],
        "campus": user["campus"],
        "avatar_url": user.get("avatar_url") or "",
        "score": user["score"],
        "ipProvince": user.get("ip_province", "未知"),
        "isVerified": bool(user.get("is_verified", False)),
    }

async def verify_websocket_user(redis, token: str) -> dict[str, Any]:
    """
    WebSocket 鉴权: 解码 token → 用户缓存
    :param redis: Redis
    :param token: 客户端发来的 JWT
    :return: 用户 id 和用户名
    """
    payload = decode_token(token)
    user_id = payload.get("user_id")
    if not isinstance(user_id, int):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token缺少用户id"
        )
    if not await is_token_session_valid(redis, payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录已失效，请重新登录"
        )

    user = await get_user_cached(redis, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在"
        )
    if user["status"] == "banned":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账户已被封禁"
        )

    return {"id": user["id"], "username": user["username"]}

async def send_code(redis,user_email:str,client_ip:str) -> None:
    """
    发送邮箱验证码,并将验证码存入Redis
    1.确认60秒的限制时间
    2.60秒未过则抛出异常,过了就查找以前已经发送的验证码
    3.将以前已经发送但是未过期的验证码全部作废
    4.生成验证码和邮件内容
    5.将验证码信息存入Redis
    6.发送验证码
    :param client_ip:注册ip
    :param redis:Redis连接
    :param user_email:用户邮箱
    :return:
    """

    user_email = (user_email or "").strip().lower()
    email_id = hash_email(user_email)
    code_key = f"captcha:register:{email_id}"
    cooldown_key = f"captcha:register:cooldown:{email_id}"
    fail_key = f"captcha:register:fail:{email_id}"

    # IP限流 半小时最多 20次
    ip_key = f"captcha:register:ip:{client_ip or 'unknown'}"
    count = await redis.incr(ip_key)
    if count == 1 or await redis.ttl(ip_key) == -1:
        await redis.expire(ip_key,1800)
    if count > 20:
        ttl = await redis.ttl(ip_key)
        minutes = max(1,(max(ttl,0) + 59) // 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"请求过于频繁,请{minutes}分钟后重试"
        )

    # 冷却 key不存在才设置成功
    ok = await redis.set(cooldown_key,1,ex=60,nx=True)
    if not ok:
        ttl = await redis.ttl(cooldown_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"请{max(ttl,1)}秒后重试"
        )

    # 生成并保存验证码
    email_code = str(secrets.randbelow(900000) + 100000)
    await redis.set(code_key,email_code,ex=300)
    await redis.delete(fail_key)

    # 发送邮件
    mail_content = f"你的验证码为{email_code},5分钟内有效,请勿将验证码告诉他人"

    try:
        await asyncio.to_thread(send_email,user_email,mail_content)
        app_logger.info("注册验证码邮件已发送 ip=%s", client_ip)
    except Exception as exc:
        # 发送失败 撤销 让用户可以立即重试
        await redis.delete(code_key,cooldown_key)
        app_logger.info(
            "发送验证码错误 原因=%s ip=%s time=%s",
            getattr(exc, "original_error", str(exc)),
            client_ip or "unknown",
            datetime.now().isoformat(timespec="seconds")
        )
        raise

async def get_seller_public_info(redis,seller_id:int) -> dict[str,Any]:
    """
    获取其他卖家公共信息
    :param redis: Redis
    :param seller_id:用户id
    :return:其他用户公共信息
    """
    user = await get_user_cached(redis, seller_id)
    if user is None or user["status"] != "normal":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在或已被封禁"
        )
    return {
        "code": 200,
        "message": "获取成功",
        "data": {
            "id": user["id"],
            "username": user["username"],
            "campus": user["campus"],
            "avatar_url": user.get("avatar_url") or "",
            "score": user["score"],
            "ip_province": user.get("ip_province", "未知"),
            "is_verified": bool(user.get("is_verified", False)),
        }
    }

async def send_reset_code(redis, user_email: str, client_ip: str, background: BackgroundTasks) -> None:
    """
    发送重置密码验证码
    :param redis:Redis
    :param user_email:用户邮箱
    :param client_ip:
    :param background:
    :return:
    """
    user_email = (user_email or "").strip().lower()
    email_id = hash_email(user_email)
    code_key = f"captcha:reset:{email_id}"
    cooldown_key = f"captcha:reset:cooldown:{email_id}"
    fail_key = f"captcha:reset:fail:{email_id}"
    ip_key = f"captcha:reset:ip:{client_ip or 'unknown'}"

    # IP 限流：半小时最多 20 次（和 send_code 一致）
    count = await redis.incr(ip_key)
    if count == 1 or await redis.ttl(ip_key) == -1:
        await redis.expire(ip_key, 1800)
    if count > 20:
        raise HTTPException(status_code=429, detail="请求过于频繁，请稍后重试")

    # 邮箱冷却：无论邮箱是否注册都生效，避免从冷却提示里猜出邮箱状态
    if not await redis.set(cooldown_key, 1, ex=60, nx=True):
        ttl = await redis.ttl(cooldown_key)
        raise HTTPException(status_code=429, detail=f"请{max(ttl, 1)}秒后重试")

    async with async_session_maker() as session:
        user_id = await session.scalar(select(User.id).where(User.email == user_email))
    if user_id is None:
        app_logger.info("重置密码：邮箱未注册 ip=%s", client_ip)
        return

    code = str(secrets.randbelow(900000) + 100000)
    await redis.set(code_key, code, ex=300)
    await redis.delete(fail_key)
    background.add_task(_send_reset_mail, user_email, code, client_ip)

async def user_reset_password(redis, user_email: str, email_code: str,new_password: str, ip: str) -> None:
    """
    重置密码
    :param redis:
    :param user_email:
    :param email_code:
    :param new_password:
    :param ip:
    :return:
    """
    user_email = (user_email or "").strip().lower()
    email_id = hash_email(user_email)
    code_key = f"captcha:reset:{email_id}"
    fail_key = f"captcha:reset:fail:{email_id}"

    saved = await redis.get(code_key)
    if saved is None:
        raise HTTPException(status_code=400, detail="验证码不存在或已过期")
    if not secrets.compare_digest(saved.encode(), (email_code or "").strip().encode()):
        await _count_register_failure(redis, code_key, fail_key)   # 满 5 次作废
        raise HTTPException(status_code=400, detail="验证码错误")

    new_hash = await password_hash_async(new_password)
    async with async_session_maker() as session, session.begin():
        user = (await session.execute(
            select(User).where(User.email == user_email).with_for_update()
        )).scalar_one_or_none()
        if user is None:
            await redis.delete(code_key, fail_key)
            raise HTTPException(status_code=400, detail="验证码不存在或已过期")
        user.password_hash = new_hash
        user_id = user.id

    await redis.delete(code_key, fail_key)      # 一次性
    await _clear_login_failures(redis, ip, user_email)
    await invalidate_user(redis, user_id)
    try:
        await revoke_all_user_sessions(redis, user_id)
    except Exception:
        # 密码已修改成功，会话撤销失败只记日志，不回滚密码
        app_logger.exception("重置密码后撤销用户会话失败 user_id=%s", user_id)
    app_logger.info("用户重置密码成功 user_id=%s ip=%s", user_id, ip)











