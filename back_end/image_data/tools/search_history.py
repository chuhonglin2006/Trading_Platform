"""用户搜索记录：Redis 存储、规范化与相似度权重。

每个用户只保留一个 Redis key，value 是 JSON 数组（旧 -> 新）。
数组元素结构：``{"keyword": str, "count": int, "last_searched_at": int}``。
写入通过 Lua 原子完成，避免并发搜索时 last-write-wins 丢记录。
"""
import json
import time
from typing import Any

from tools.logger import get_logger

logger = get_logger(__name__, "redis")

# 搜索词长度上限（与搜索接口的 50 字关键词上限区别开：这里限制的是入库词长）
SEARCH_KEYWORD_MAX_LENGTH = 30

# 每个用户最多保留 20 个不同的搜索词，30 天未再搜索自动过期
SEARCH_HISTORY_MAX_ITEMS = 20
SEARCH_HISTORY_TTL_SECONDS = 30 * 24 * 3600

SEARCH_HISTORY_KEY_PREFIX = "search:history:"
RECOMMEND_VERSION_KEY_PREFIX = "recommend:ver:"
RECOMMEND_VERSION_TTL_SECONDS = 30 * 24 * 3600

# 推荐只取最近 10 个不同的搜索词（权重已包含重复次数与时间衰减）
RECOMMEND_MAX_KEYWORDS = 10

# 关键词权重 = 基础分 * 时间因子 * 频率因子
# 时间因子：刚搜过 1.5，7 天前 1.25，30 天前约 1.0255
# 频率因子：1 次 1.0，2 次 1.15，10 次及以上 2.35
KEYWORD_WEIGHT_BASE = 1.0
KEYWORD_WEIGHT_RECENCY_BONUS = 0.5
KEYWORD_WEIGHT_RECENCY_HALF_LIFE_DAYS = 7.0
KEYWORD_WEIGHT_FREQ_STEP = 0.15
KEYWORD_WEIGHT_FREQ_MAX_COUNT = 10


def normalize_search_keyword(keyword: str | None) -> str | None:
    """搜索词规范化：去首尾空白、转小写、截断到 30 字，空串返回 None。"""
    if not isinstance(keyword, str):
        return None
    normalized = keyword.strip().lower()[:SEARCH_KEYWORD_MAX_LENGTH].strip()
    return normalized or None


def search_history_key(user_id: int) -> str:
    return f"{SEARCH_HISTORY_KEY_PREFIX}{user_id}"


def recommendation_version_key(user_id: int) -> str:
    return f"{RECOMMEND_VERSION_KEY_PREFIX}{user_id}"


# 取出并回写历史记录：过滤过期项、同词合并计数并移到末尾、超长截断。
# 始终至少写入当前关键词，所以 cjson.encode 的结果一定是 JSON 数组。
_RECORD_SEARCH_LUA = """
local raw = redis.call('GET', KEYS[1])
local items = {}
local now = tonumber(ARGV[2])
local ttl = tonumber(ARGV[3])

if raw then
    local ok, decoded = pcall(cjson.decode, raw)
    if ok and type(decoded) == 'table' then
        for _, item in ipairs(decoded) do
            if type(item) == 'table' and type(item['keyword']) == 'string' then
                local last = tonumber(item['last_searched_at']) or 0
                local count = tonumber(item['count']) or 1
                if last >= (now - ttl) and count > 0 then
                    table.insert(items, {
                        keyword = item['keyword'],
                        count = count,
                        last_searched_at = last
                    })
                end
            end
        end
    end
end

local found = nil
for i, item in ipairs(items) do
    if item['keyword'] == ARGV[1] then
        found = i
        break
    end
end

if found then
    local existing = table.remove(items, found)
    table.insert(items, {
        keyword = existing['keyword'],
        count = existing['count'] + 1,
        last_searched_at = now
    })
else
    table.insert(items, {
        keyword = ARGV[1],
        count = 1,
        last_searched_at = now
    })
end

local max_items = tonumber(ARGV[4])
while #items > max_items do
    table.remove(items, 1)
end

redis.call('SET', KEYS[1], cjson.encode(items), 'EX', ttl)
return #items
"""


async def get_recommendation_version(redis, user_id: int) -> str:
    """读取用户推荐缓存版本，Redis 异常时退回版本 0。"""
    try:
        return await redis.get(recommendation_version_key(user_id)) or "0"
    except Exception:
        logger.exception("推荐缓存版本读取失败 user_id=%s", user_id)
        return "0"


async def bump_recommendation_version(redis, user_id: int) -> int | None:
    """递增版本号，使该用户旧的推荐缓存立即失去引用。

    版本号带 30 天 TTL；没有搜索记录后即使版本号过期，旧推荐缓存也早已
    在 5 分钟 TTL 内自然淘汰，不需要额外清理。
    """
    try:
        pipe = redis.pipeline(transaction=True)
        pipe.incr(recommendation_version_key(user_id))
        pipe.expire(
            recommendation_version_key(user_id),
            RECOMMEND_VERSION_TTL_SECONDS,
        )
        version, _ = await pipe.execute()
        return int(version)
    except Exception:
        logger.exception("推荐缓存版本更新失败 user_id=%s", user_id)
        return None


async def record_search_keyword(redis, user_id: int, keyword: str) -> bool:
    """记录一次用户搜索。失败只记录日志，不能影响搜索主流程。"""
    normalized = normalize_search_keyword(keyword)
    if not normalized:
        return False
    try:
        now = int(time.time())
        await redis.eval(
            _RECORD_SEARCH_LUA,
            1,
            search_history_key(user_id),
            normalized,
            str(now),
            str(SEARCH_HISTORY_TTL_SECONDS),
            str(SEARCH_HISTORY_MAX_ITEMS),
        )
    except Exception:
        logger.exception(
            "记录用户搜索词失败 user_id=%s keyword=%s",
            user_id,
            normalized,
        )
        return False

    # 新搜索令旧的推荐缓存失效。版本更新失败不影响搜索。
    await bump_recommendation_version(redis, user_id)
    return True


async def get_search_history(
    redis,
    user_id: int,
    now: float | None = None,
) -> list[dict[str, Any]]:
    """读取用户未过期的搜索记录，按最近搜索时间倒序返回。

    读取失败或坏数据按无记录处理，保证推荐接口不报错。
    """
    try:
        raw = await redis.get(search_history_key(user_id))
    except Exception:
        logger.exception("读取用户搜索记录失败 user_id=%s", user_id)
        return []
    if not raw:
        return []
    try:
        decoded = json.loads(raw)
    except (TypeError, ValueError):
        logger.warning("用户搜索记录内容损坏 user_id=%s", user_id)
        return []
    if not isinstance(decoded, list):
        return []

    current = time.time() if now is None else now
    items: list[dict[str, Any]] = []
    # 存储顺序是旧 -> 新。倒序读取后再按时间稳定排序，
    # 这样同一秒内的多次搜索也能让最新搜索的词排在前面。
    for item in reversed(decoded):
        if not isinstance(item, dict):
            continue
        normalized = normalize_search_keyword(item.get("keyword"))
        if not normalized:
            continue
        try:
            count = int(item.get("count") or 0)
            last_searched_at = int(item.get("last_searched_at") or 0)
        except (TypeError, ValueError):
            continue
        if count <= 0:
            continue
        if last_searched_at < current - SEARCH_HISTORY_TTL_SECONDS:
            continue
        items.append({
            "keyword": normalized,
            "count": count,
            "last_searched_at": last_searched_at,
        })
    items.sort(key=lambda row: row["last_searched_at"], reverse=True)
    return items


def calculate_keyword_weight(
    count: int,
    last_searched_at: float | int,
    now: float | None = None,
) -> float:
    """单个搜索词的权重：越近越高、被重复搜索越高。

    最近搜索时间在未来（时钟偏差）时按 0 秒处理，不让权重被放大。
    """
    current = time.time() if now is None else now
    age_seconds = max(current - float(last_searched_at), 0.0)
    age_days = age_seconds / 86400.0
    recency_factor = (
        1.0
        + KEYWORD_WEIGHT_RECENCY_BONUS
        * 0.5 ** (age_days / KEYWORD_WEIGHT_RECENCY_HALF_LIFE_DAYS)
    )
    extra_count = min(max(int(count) - 1, 0), KEYWORD_WEIGHT_FREQ_MAX_COUNT - 1)
    frequency_factor = 1.0 + KEYWORD_WEIGHT_FREQ_STEP * extra_count
    return round(
        KEYWORD_WEIGHT_BASE * recency_factor * frequency_factor,
        6,
    )


async def get_weighted_search_terms(
    redis,
    user_id: int,
    now: float | None = None,
) -> list[dict[str, Any]]:
    """取用户最近的若干个搜索词及其权重，供推荐排序使用。"""
    current = time.time() if now is None else now
    history = await get_search_history(redis, user_id, now=current)
    terms: list[dict[str, Any]] = []
    for item in history[:RECOMMEND_MAX_KEYWORDS]:
        terms.append({
            "keyword": item["keyword"],
            "weight": calculate_keyword_weight(
                item["count"],
                item["last_searched_at"],
                now=current,
            ),
            "count": item["count"],
            "last_searched_at": item["last_searched_at"],
        })
    return terms


async def clear_search_history(redis, user_id: int) -> bool:
    """清除搜索记录，并让该用户的推荐缓存立即失效。"""
    try:
        await redis.delete(search_history_key(user_id))
        await bump_recommendation_version(redis, user_id)
        return True
    except Exception:
        logger.exception("清除用户搜索记录失败 user_id=%s", user_id)
        return False
