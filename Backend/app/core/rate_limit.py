import hashlib
import ipaddress
import logging
import time

from redis import Redis
from redis.exceptions import RedisError

from app.core.config import REDIS_URL

IP_LIMIT = 300
CODE_LIMIT = 5000
WINDOW_SECONDS = 60
logger = logging.getLogger(__name__)

redis = Redis.from_url(
    REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=0.1,
    socket_timeout=0.1,
)

LUA_LIMIT = """
-- Count this request for the IP and for the code; the first hit starts the 1-minute timer.
local ip_hits = redis.call("INCR", KEYS[1])
if ip_hits == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[3])
end

local code_hits = redis.call("INCR", KEYS[2])
if code_hits == 1 then
    redis.call("EXPIRE", KEYS[2], ARGV[3])
end

-- Compare both counters with their limits.
local ip_limit = tonumber(ARGV[1])
local code_limit = tonumber(ARGV[2])
local ip_remaining = math.max(0, ip_limit - ip_hits)
local code_remaining = math.max(0, code_limit - code_hits)
local ip_allowed = ip_hits <= ip_limit
local code_allowed = code_hits <= code_limit
local allowed = ip_allowed and code_allowed

-- If blocked, tell the caller how many seconds until the window resets.
local retry = 0
if not ip_allowed then
    retry = tonumber(redis.call("TTL", KEYS[1])) or 1
end
if not code_allowed then
    local code_retry = tonumber(redis.call("TTL", KEYS[2])) or 1
    if retry == 0 or code_retry < retry then retry = code_retry end
end

local rate_limit = ip_limit
if code_remaining < ip_remaining then rate_limit = code_limit end

return {
    allowed and 1 or 0,
    math.min(ip_remaining, code_remaining),
    retry,
    rate_limit
}
"""


def request_ip(request):
    # No proxy sits in front of the app, so the connection address is the real client.
    # X-Forwarded-For is ignored on purpose: anyone could fake it to dodge the limit.
    return request.client.host if request.client else "unknown"


def normalized_ip(ip_address):
    try:
        address = ipaddress.ip_address(ip_address)
    except ValueError:
        return ip_address
    # IPv6 users get a whole /64 block, so one person cannot dodge the limit with many addresses.
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


def check_rate_limit(ip_address, code, now=None):
    now = int(time.time()) if now is None else int(now)
    window_start = now // WINDOW_SECONDS * WINDOW_SECONDS
    seconds_left = max(1, window_start + WINDOW_SECONDS - now)
    # Keep only a hash of the IP in Redis keys, never the address itself.
    ip_hash = hashlib.sha256(normalized_ip(ip_address).encode()).hexdigest()
    ip_name = f"snip:ip:{ip_hash}:{window_start}"
    code_name = f"snip:code:{code}:{window_start}"

    try:
        # One atomic Lua call checks and counts both limits, so parallel requests cannot slip through.
        result = redis.eval(
            LUA_LIMIT,
            2,
            ip_name,
            code_name,
            IP_LIMIT,
            CODE_LIMIT,
            seconds_left,
        )
        decision = {
            "allowed": bool(result[0]),
            "remaining": int(result[1]),
            "retry_after": int(result[2]),
            "limit": int(result[3]),
        }
    # If Redis is down, let people through: a broken limiter must not break redirects.
    except RedisError:
        logger.exception("Redis rate-limit check failed; allowing redirect")
        return {
            "allowed": True,
            "remaining": IP_LIMIT,
            "retry_after": 1,
            "limit": IP_LIMIT,
        }

    return decision


EMAIL_REQUEST_LIMIT = 5
EMAIL_REQUEST_WINDOW = 15 * 60


def check_daily_limit(name, limit, window_seconds):
    """Count one action; return 0 if allowed, else the seconds to wait."""
    key = "snip:limit:" + hashlib.sha256(name.encode()).hexdigest()
    try:
        hits = redis.incr(key)
        if hits == 1:
            redis.expire(key, window_seconds)
        if hits > limit:
            return max(1, redis.ttl(key))
    except RedisError:
        logger.exception("Redis limit check failed; allowing request")
    return 0
