import hashlib
import json
import os
from typing import Any
import redis

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
DEFAULT_TTL_SECONDS = int(os.getenv("REDIS_CACHE_TTL", "3600"))


class QueryCache:
    def __init__(self, url: str = REDIS_URL, ttl_seconds: int = DEFAULT_TTL_SECONDS):
        self.url = url
        self.ttl_seconds = ttl_seconds
        self._client = redis.Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=1,
        )

    @staticmethod
    def build_key(
        schema: str,
        question: str,
        model_name: str = "gemini-3.5-flash-lite",
    ) -> str:
        normalized = (
            f"{model_name}::"
            f"{' '.join((schema or '').strip().split()).lower()}::"
            f"{' '.join((question or '').strip().split()).lower()}"
        )
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        return f"text2sql:v1:{digest}"

    def ping(self) -> bool:
        try:
            return bool(self._client.ping())
        except redis.RedisError:
            return False

    def get(self, key: str) -> tuple[bool, Any | None]:
        try:
            raw = self._client.get(key)
            if raw is None:
                return False, None
            return True, json.loads(raw)
        except redis.RedisError:
            return False, None

    def set(self, key: str, payload: Any) -> bool:
        try:
            self._client.setex(key, self.ttl_seconds, json.dumps(payload, default=str))
            return True
        except redis.RedisError:
            return False