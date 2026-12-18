"""Redis配置"""
import os
from pathlib import Path

import redis.asyncio as aioredis
from dotenv import load_dotenv
from fastapi import Request
from redis.exceptions import AuthenticationError, ConnectionError, TimeoutError
from tools.logger import get_logger

logger = get_logger(__name__, "redis")

key_env_path = Path(__file__).resolve().parent.parent / "keys.env"
load_dotenv(key_env_path)
REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
# Redis 6+ 的 ACL 如果不用默认用户，需要在 keys.env 里额外配置 REDIS_USERNAME
REDIS_USERNAME = os.getenv("REDIS_USERNAME") or None
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
REDIS_MAX_CONNECTIONS = int(os.getenv("REDIS_MAX_CONNECTIONS", 50))


pool = aioredis.BlockingConnectionPool(
    host=REDIS_HOST,
    port=REDIS_PORT,
    username=REDIS_USERNAME,
    password=REDIS_PASSWORD,
    max_connections=REDIS_MAX_CONNECTIONS,
    decode_responses=True,
    timeout=5,
    socket_connect_timeout=3,
    socket_timeout=3,
    db=0,
    health_check_interval=30
)




async def redis_content():
    """ 获取Redis连接 """
    redis_client = aioredis.Redis(connection_pool=pool)
    try:
        await redis_client.ping()
    except AuthenticationError as e:
        logger.exception(
            "Redis认证失败 host=%s port=%s username=%s，请检查 keys.env 的 REDIS_USERNAME / REDIS_PASSWORD 与服务器 Redis 配置是否一致",
            REDIS_HOST,
            REDIS_PORT,
            REDIS_USERNAME
        )
        raise RuntimeError("Redis认证失败，请检查 REDIS_USERNAME / REDIS_PASSWORD 配置") from e
    except TimeoutError as e:
        logger.exception(
            "Redis连接超时 host=%s port=%s",
            REDIS_HOST,
            REDIS_PORT
        )
        raise RuntimeError("Redis连接超时") from e
    except ConnectionError as e:
        logger.exception(
            "Redis连接错误 host=%s port=%s",
            REDIS_HOST,
            REDIS_PORT
        )
        raise RuntimeError("Redis连接错误") from e
    except Exception as e:
        logger.exception(
            "Redis连接异常 host=%s port=%s",
            REDIS_HOST,
            REDIS_PORT
        )
        raise RuntimeError("Redis连接异常") from e
    logger.info(
        "Redis连接成功 host=%s port=%s max_connections=%s",
        REDIS_HOST,
        REDIS_PORT,
        REDIS_MAX_CONNECTIONS
    )
    return redis_client

async def redis_close(client:aioredis.Redis):
    """ 关闭Redis连接 """
    try:
        await client.aclose()
        await pool.aclose()
    except Exception:
        logger.exception("关闭Redis连接失败")
        raise
    logger.info("Redis连接池已关闭")

async def get_redis(request:Request) -> aioredis.Redis:
    return request.app.state.redis











