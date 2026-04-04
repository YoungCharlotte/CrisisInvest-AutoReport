"""CoinGecko API 客户端 — 免费 Key，30次/分钟限速"""
import time
import httpx
from typing import Any
from src.cache import cache
from src.config import CACHE_TTL, COINGECKO_API_KEY, PROXY_URL

BASE_URL = "https://api.coingecko.com/api/v3"
TIMEOUT = 15
RATE_LIMIT = 30       # 次/分钟
RATE_WINDOW = 60.0    # 秒


class CoinGeckoClient:
    def __init__(self):
        self._request_times: list[float] = []

    def _throttle(self):
        """简单滑动窗口限速：确保 60 秒内不超过 30 次"""
        now = time.time()
        self._request_times = [t for t in self._request_times if now - t < RATE_WINDOW]
        if len(self._request_times) >= RATE_LIMIT:
            sleep_time = RATE_WINDOW - (now - self._request_times[0]) + 0.1
            if sleep_time > 0:
                time.sleep(sleep_time)
        self._request_times.append(time.time())

    def _get(self, path: str, params: dict = None) -> Any | None:
        self._throttle()
        headers = {}
        if COINGECKO_API_KEY:
            headers["x-cg-demo-api-key"] = COINGECKO_API_KEY
        try:
            r = httpx.get(f"{BASE_URL}{path}", params=params, headers=headers,
                          timeout=TIMEOUT, proxy=PROXY_URL)
            if r.status_code == 429:
                print("[CoinGecko] 触发限速，等待 60 秒...")
                time.sleep(61)
                return self._get(path, params)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"[CoinGecko] 请求失败 {path}: {e}")
            return None

    def get_coin(self, coin_id: str) -> dict | None:
        """获取代币详情：FDV、市值、流通量等"""
        key = f"cg_coin_{coin_id}"
        cached = cache.get(key, CACHE_TTL["coingecko_fdv"])
        if cached is not None:
            return cached
        data = self._get(f"/coins/{coin_id}", params={
            "localization": "false",
            "tickers": "false",
            "market_data": "true",
            "community_data": "false",
            "developer_data": "false",
        })
        if data:
            cache.set(key, data)
        return data

    def get_market_chart(self, coin_id: str, days: int = 90) -> dict | None:
        """获取历史价格"""
        key = f"cg_chart_{coin_id}_{days}d"
        cached = cache.get(key, CACHE_TTL["coingecko_history"])
        if cached is not None:
            return cached
        data = self._get(f"/coins/{coin_id}/market_chart", params={
            "vs_currency": "usd",
            "days": days,
            "interval": "daily",
        })
        if data:
            cache.set(key, data)
        return data

    def get_price(self, coin_ids: list[str]) -> dict | None:
        """批量获取当前价格"""
        ids_str = ",".join(coin_ids)
        key = f"cg_price_{ids_str}"
        cached = cache.get(key, CACHE_TTL["coingecko_price"])
        if cached is not None:
            return cached
        data = self._get("/simple/price", params={
            "ids": ids_str,
            "vs_currencies": "usd",
            "include_market_cap": "true",
            "include_24hr_change": "true",
        })
        if data:
            cache.set(key, data)
        return data

    def get_coin_list(self) -> list | None:
        """获取所有代币列表（用于名称→ID 映射）"""
        key = "cg_coin_list"
        cached = cache.get(key, CACHE_TTL["coingecko_list"])
        if cached is not None:
            return cached
        data = self._get("/coins/list")
        if data:
            cache.set(key, data)
        return data

    def search_coin(self, name: str) -> list[dict]:
        """按名称搜索 coin_id，返回候选列表"""
        key = f"cg_search_{name}"
        cached = cache.get(key, CACHE_TTL["coingecko_list"])
        if cached is not None:
            return cached
        data = self._get("/search", params={"query": name})
        if not data:
            return []
        results = []
        for coin in data.get("coins", [])[:10]:
            results.append({
                "id": coin.get("id"),
                "name": coin.get("name"),
                "symbol": coin.get("symbol"),
                "market_cap_rank": coin.get("market_cap_rank"),
            })
        cache.set(key, results)
        return results

    def get_fdv(self, coin_id: str) -> float | None:
        """提取 FDV（fully diluted valuation）"""
        data = self.get_coin(coin_id)
        if not data:
            return None
        return data.get("market_data", {}).get("fully_diluted_valuation", {}).get("usd")

    def get_market_cap(self, coin_id: str) -> float | None:
        """提取市值"""
        data = self.get_coin(coin_id)
        if not data:
            return None
        return data.get("market_data", {}).get("market_cap", {}).get("usd")

    def get_current_price(self, coin_id: str) -> float | None:
        """提取当前价格"""
        data = self.get_coin(coin_id)
        if not data:
            return None
        return data.get("market_data", {}).get("current_price", {}).get("usd")

    def get_circulating_supply(self, coin_id: str) -> float | None:
        data = self.get_coin(coin_id)
        if not data:
            return None
        return data.get("market_data", {}).get("circulating_supply")

    def get_total_supply(self, coin_id: str) -> float | None:
        data = self.get_coin(coin_id)
        if not data:
            return None
        return data.get("market_data", {}).get("total_supply")
