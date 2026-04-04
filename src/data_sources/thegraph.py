"""The Graph API 客户端 — GraphQL，每次分析控制 ≤20 次查询"""
import httpx
from typing import Any
from src.cache import cache
from src.config import CACHE_TTL, THE_GRAPH_API_KEY, PROXY_URL

GATEWAY_URL = "https://gateway.thegraph.com/api/{api_key}/subgraphs/id/{subgraph_id}"
TIMEOUT = 20


class TheGraphClient:
    def __init__(self):
        self._query_count = 0
        self.QUERY_BUDGET = 20  # 每次分析最多查询次数

    def reset_query_count(self):
        self._query_count = 0

    def query(self, subgraph_id: str, gql_query: str, variables: dict = None) -> dict | None:
        """执行 GraphQL 查询"""
        if self._query_count >= self.QUERY_BUDGET:
            print(f"[TheGraph] 已达查询预算上限 ({self.QUERY_BUDGET})，跳过查询")
            return None

        cache_key = f"thegraph_{subgraph_id}_{hash(gql_query)}_{hash(str(variables))}"
        cached = cache.get(cache_key, CACHE_TTL["thegraph"])
        if cached is not None:
            return cached

        if not THE_GRAPH_API_KEY:
            print("[TheGraph] 未配置 API Key，跳过")
            return None

        url = GATEWAY_URL.format(api_key=THE_GRAPH_API_KEY, subgraph_id=subgraph_id)
        payload = {"query": gql_query}
        if variables:
            payload["variables"] = variables

        try:
            r = httpx.post(url, json=payload, timeout=TIMEOUT, proxy=PROXY_URL)
            r.raise_for_status()
            result = r.json()
            self._query_count += 1
            if "errors" in result:
                print(f"[TheGraph] GraphQL 错误: {result['errors']}")
                return None
            data = result.get("data")
            if data:
                cache.set(cache_key, data)
            return data
        except Exception as e:
            print(f"[TheGraph] 查询失败 subgraph={subgraph_id}: {e}")
            return None

    def get_daily_active_users(self, subgraph_id: str, days: int = 30) -> list | None:
        """查询日活跃地址数（需对应 subgraph 支持 dailySnapshots）"""
        gql = """
        query DailyUsers($days: Int!) {
          dailySnapshots(first: $days, orderBy: date, orderDirection: desc) {
            date
            dailyActiveUsers
          }
        }
        """
        data = self.query(subgraph_id, gql, {"days": days})
        if not data:
            return None
        return data.get("dailySnapshots")

    def get_daily_volume(self, subgraph_id: str, days: int = 30) -> list | None:
        """查询日交易量"""
        gql = """
        query DailyVolume($days: Int!) {
          dailySnapshots(first: $days, orderBy: date, orderDirection: desc) {
            date
            dailyVolumeUSD
          }
        }
        """
        data = self.query(subgraph_id, gql, {"days": days})
        if not data:
            return None
        return data.get("dailySnapshots")

    def get_token_holders(self, subgraph_id: str) -> dict | None:
        """查询代币持有地址信息"""
        gql = """
        {
          tokenDayDatas(first: 1, orderBy: date, orderDirection: desc) {
            date
            totalValueLocked
            dailyTransactionCount
          }
        }
        """
        return self.query(subgraph_id, gql)

    def get_protocol_metrics(self, subgraph_id: str) -> dict | None:
        """通用协议指标查询"""
        gql = """
        {
          protocols(first: 1) {
            id
            name
            totalValueLockedUSD
            cumulativeUniqueUsers
            cumulativeVolumeUSD
          }
        }
        """
        return self.query(subgraph_id, gql)