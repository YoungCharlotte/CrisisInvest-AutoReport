"""Dune Analytics API 客户端 — 预算控制：单次文档刷新 ≤5 次 API 调用"""
import hashlib
import time
import httpx
from typing import Any
from src.cache import cache
from src.config import CACHE_TTL, DUNE_API_KEY, PROXY_URL

BASE_URL = "https://api.dune.com/api/v1"
TIMEOUT = 30
MAX_CALLS_PER_REFRESH = 5


class DuneClient:
    def __init__(self):
        self._call_count = 0

    def reset_budget(self):
        """重置调用计数（每次文档刷新开始时调用）"""
        self._call_count = 0

    @property
    def remaining_budget(self) -> int:
        return MAX_CALLS_PER_REFRESH - self._call_count

    def _headers(self) -> dict:
        return {"X-Dune-API-Key": DUNE_API_KEY or ""}

    def _get(self, path: str, params: dict = None) -> Any | None:
        try:
            r = httpx.get(
                f"{BASE_URL}{path}",
                params=params,
                headers=self._headers(),
                timeout=TIMEOUT,
                proxy=PROXY_URL,
            )
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"[Dune] 请求失败 {path}: {e}")
            return None

    def _post(self, path: str, json_data: dict = None) -> Any | None:
        try:
            r = httpx.post(
                f"{BASE_URL}{path}",
                json=json_data or {},
                headers=self._headers(),
                timeout=TIMEOUT,
                proxy=PROXY_URL,
            )
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"[Dune] 请求失败 {path}: {e}")
            return None

    def get_query_results(self, query_id: int, params: dict = None) -> dict | None:
        """获取查询结果（优先使用缓存的最新结果）"""
        params_hash = hashlib.md5(str(sorted((params or {}).items())).encode()).hexdigest()[:8]
        cache_key = f"dune_query_{query_id}_{params_hash}"
        cached = cache.get(cache_key, CACHE_TTL["dune"])
        if cached is not None:
            return cached

        if self._call_count >= MAX_CALLS_PER_REFRESH:
            print(f"[Dune] 已达单次刷新调用上限 ({MAX_CALLS_PER_REFRESH})")
            return None

        self._call_count += 1
        data = self._get(f"/query/{query_id}/results", params=params)
        if data:
            cache.set(cache_key, data)
        return data

    def execute_query(self, query_id: int, params: dict = None) -> dict | None:
        """执行新查询（消耗额度），等待结果"""
        if self._call_count >= MAX_CALLS_PER_REFRESH:
            print(f"[Dune] 已达单次刷新调用上限 ({MAX_CALLS_PER_REFRESH})")
            return None

        self._call_count += 1
        result = self._post(f"/query/{query_id}/execute", json_data={
            "query_parameters": params or {}
        })
        if not result:
            return None

        execution_id = result.get("execution_id")
        if not execution_id:
            return None

        for _ in range(30):
            time.sleep(2)
            status = self._get(f"/execution/{execution_id}/status")
            if not status:
                continue
            state = status.get("state")
            if state == "QUERY_STATE_COMPLETED":
                return self._get(f"/execution/{execution_id}/results")
            if state in ("QUERY_STATE_FAILED", "QUERY_STATE_CANCELLED"):
                print(f"[Dune] 查询执行失败: {state}")
                return None

        print("[Dune] 查询超时")
        return None

    def get_dau(self, query_id: int, params: dict = None) -> int | None:
        """从 Dune 查询结果中提取日活跃地址数"""
        data = self.get_query_results(query_id, params)
        if not data:
            return None
        rows = data.get("result", {}).get("rows", [])
        if not rows:
            return None
        latest = rows[0]
        for key in ("active_addresses", "dau", "daily_active_users", "unique_users"):
            if key in latest:
                return int(latest[key])
        return None

    def get_volume(self, query_id: int, params: dict = None) -> float | None:
        """从 Dune 查询结果中提取交易量"""
        data = self.get_query_results(query_id, params)
        if not data:
            return None
        rows = data.get("result", {}).get("rows", [])
        if not rows:
            return None
        latest = rows[0]
        for key in ("volume", "daily_volume", "volume_usd", "trading_volume"):
            if key in latest:
                return float(latest[key])
        return None
