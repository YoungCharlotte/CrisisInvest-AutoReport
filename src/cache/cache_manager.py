import json
import os
import time
import hashlib
from typing import Any


class CacheManager:
    def __init__(self, cache_dir: str):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)

    def get(self, key: str, ttl: int) -> Any | None:
        """获取缓存，若超时或不存在则返回 None"""
        path = self._cache_path(key)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                entry = json.load(f)
            if time.time() - entry["timestamp"] > ttl:
                return None
            return entry["data"]
        except (json.JSONDecodeError, KeyError, OSError):
            return None

    def set(self, key: str, data: Any) -> None:
        """写入缓存"""
        path = self._cache_path(key)
        entry = {"timestamp": time.time(), "data": data}
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(entry, f, ensure_ascii=False, indent=2)
        except OSError:
            pass  # 缓存写失败不阻塞流程

    def invalidate(self, key: str) -> None:
        """删除指定缓存"""
        path = self._cache_path(key)
        if os.path.exists(path):
            os.remove(path)

    def _cache_path(self, key: str) -> str:
        safe_key = hashlib.md5(key.encode()).hexdigest()
        return os.path.join(self.cache_dir, f"{safe_key}.json")


# 延迟初始化，避免 import 时就依赖 config
_cache_instance: CacheManager | None = None


def _get_cache() -> CacheManager:
    global _cache_instance
    if _cache_instance is None:
        from src.config import CACHE_DIR
        _cache_instance = CacheManager(CACHE_DIR)
    return _cache_instance


class _LazyCache:
    """代理对象，让 `from src.cache import cache` 在 config 未加载时也安全"""
    def get(self, key, ttl):
        return _get_cache().get(key, ttl)

    def set(self, key, data):
        return _get_cache().set(key, data)

    def invalidate(self, key):
        return _get_cache().invalidate(key)


cache = _LazyCache()