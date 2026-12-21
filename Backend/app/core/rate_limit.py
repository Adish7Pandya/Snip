import hashlib
import ipaddress
import logging
import time

from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import REDIS_URL, TRUSTED_PROXY_IPS
from app.core.database import pool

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
local ip_hits = redis.call("INCR", KEYS[1])
if ip_hits == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[3])
end

local code_hits = redis.call("INCR", KEYS[2])
if code_hits == 1 then
    redis.call("EXPIRE", KEYS[2], ARGV[3])
end

local ip_limit = tonumber(ARGV[1])
local code_limit = tonumber(ARGV[2])
local ip_remaining = math.max(0, ip_limit - ip_hits)
local code_remaining = math.max(0, code_limit - code_hits)
local ip_allowed = ip_hits <= ip_limit
local code_allowed = code_hits <= code_limit
local allowed = ip_allowed and code_allowed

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
    peer = request.client.host if request.client else "unknown"
    try:
        peer_address = ipaddress.ip_address(peer)
        trusted = [ipaddress.ip_network(item, strict=False) for item in TRUSTED_PROXY_IPS]
    except ValueError:
        return peer

    if not any(peer_address in network for network in trusted):
        return peer

    forwarded = request.headers.get("x-forwarded-for", "")
    chain = [part.strip() for part in forwarded.split(",") if part.strip()]
    for value in reversed(chain):
        try:
            address = ipaddress.ip_address(value)
        except ValueError:
            continue
        if not any(address in network for network in trusted):
            return str(address)
    return peer


def normalized_ip(ip_address):
    try:
        address = ipaddress.ip_address(ip_address)
    except ValueError:
        return ip_address
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


def check_rate_limit(ip_address, code, now=None):
    now = int(time.time()) if now is None else int(now)
    window_start = now // WINDOW_SECONDS * WINDOW_SECONDS
    seconds_left = max(1, window_start + WINDOW_SECONDS - now)
    ip_hash = hashlib.sha256(normalized_ip(ip_address).encode()).hexdigest()
    ip_name = f"snip:ip:{ip_hash}:{window_start}"
    code_name = f"snip:code:{code}:{window_start}"

    try:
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
    except RedisError:
        logger.exception("Redis rate-limit check failed; allowing redirect")
        return {
            "allowed": True,
            "remaining": IP_LIMIT,
            "retry_after": 1,
            "limit": IP_LIMIT,
        }

    store_counts(ip_name, code_name, window_start)
    return decision


def store_counts(ip_name, code_name, window_start):
    try:
        with pool.connection(timeout=0.1) as db:
            for key in (ip_name, code_name):
                db.execute(
                    "INSERT INTO rate_limits (key, window_start, hits) "
                    "VALUES (%s, to_timestamp(%s), 1) "
                    "ON CONFLICT (key, window_start) "
                    "DO UPDATE SET hits = rate_limits.hits + 1",
                    (key, window_start),
                )
    except (PsycopgError, PoolTimeout):
        logger.exception("Could not save rate-limit counters to PostgreSQL")
