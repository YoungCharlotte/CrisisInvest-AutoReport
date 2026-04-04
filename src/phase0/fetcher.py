"""Step 3: 实时数据拉取 — 整合5个平台 API"""
from __future__ import annotations

from src.data_sources.defillama import DefiLlamaClient
from src.data_sources.coingecko import CoinGeckoClient
from src.data_sources.dune import DuneClient
from src.data_sources.snapshot import SnapshotClient
from src.data_sources.github_client import GitHubClient
from src.phase0.models import DataPoint, DataType, ApiSource


class DataFetcher:
    """统一数据拉取接口，根据 DataPoint 的 api_source 分发到对应客户端

    内置去重缓存：相同 (api_source, data_type, api_params) 的请求只调用一次 API。
    """

    def __init__(self):
        self.defillama = DefiLlamaClient()
        self.coingecko = CoinGeckoClient()
        self.dune = DuneClient()
        self.snapshot = SnapshotClient()
        self.github = GitHubClient()
        self._fetch_cache: dict[str, float | int | None] = {}

    def _cache_key(self, dp: DataPoint) -> str:
        """生成去重缓存 key"""
        params_str = "&".join(f"{k}={v}" for k, v in sorted(dp.api_params.items()))
        return f"{dp.api_source.value}:{dp.data_type.value}:{params_str}"

    def fetch(self, data_point: DataPoint) -> float | int | None:
        """根据数据点描述拉取最新数据，返回原始数值（相同请求自动去重）"""
        key = self._cache_key(data_point)
        if key in self._fetch_cache:
            return self._fetch_cache[key]

        source = data_point.api_source
        params = data_point.api_params
        dt = data_point.data_type

        result = None
        try:
            if source == ApiSource.DEFILLAMA:
                result = self._fetch_defillama(dt, params)
            elif source == ApiSource.COINGECKO:
                result = self._fetch_coingecko(dt, params)
            elif source == ApiSource.DUNE:
                result = self._fetch_dune(dt, params)
            elif source == ApiSource.SNAPSHOT:
                result = self._fetch_snapshot(dt, params)
            elif source == ApiSource.GITHUB:
                result = self._fetch_github(dt, params)
        except Exception as e:
            print(f"[Fetcher] {source.value} 拉取失败 ({dt.value}): {e}")

        self._fetch_cache[key] = result
        return result

    def _fetch_defillama(self, dt: DataType, params: dict) -> float | None:
        slug = params.get("slug", "")
        if not slug:
            return None

        if dt == DataType.TVL:
            return self.defillama.get_tvl_auto(slug)
        elif dt == DataType.FEES:
            return self.defillama.get_fees_auto(slug)
        elif dt == DataType.REVENUE:
            return self.defillama.get_revenue_auto(slug)
        return None

    def _fetch_coingecko(self, dt: DataType, params: dict) -> float | None:
        coin_id = params.get("coin_id", "")
        if not coin_id:
            return None

        if dt == DataType.PRICE:
            return self.coingecko.get_current_price(coin_id)
        elif dt == DataType.FDV:
            return self.coingecko.get_fdv(coin_id)
        elif dt == DataType.MARKET_CAP:
            return self.coingecko.get_market_cap(coin_id)
        elif dt == DataType.CIRCULATING_SUPPLY:
            return self.coingecko.get_circulating_supply(coin_id)
        elif dt == DataType.TOTAL_SUPPLY:
            return self.coingecko.get_total_supply(coin_id)
        return None

    def _fetch_dune(self, dt: DataType, params: dict) -> float | int | None:
        query_id = params.get("query_id")
        if not query_id:
            return None
        query_params = params.get("query_params", {})

        if dt == DataType.DAU:
            return self.dune.get_dau(int(query_id), query_params)
        elif dt == DataType.VOLUME:
            return self.dune.get_volume(int(query_id), query_params)
        return None

    def _fetch_snapshot(self, dt: DataType, params: dict) -> float | int | None:
        space_id = params.get("space_id", "")
        if not space_id:
            return None

        summary = self.snapshot.get_governance_summary(space_id)
        if not summary:
            return None

        if dt == DataType.PROPOSALS:
            return summary.get("total_proposals")
        elif dt == DataType.VOTING_RATE:
            return summary.get("avg_participation_rate")
        return None

    def _fetch_github(self, dt: DataType, params: dict) -> float | int | None:
        owner = params.get("owner", "")
        repo = params.get("repo", "")
        if not owner:
            return None

        if dt == DataType.COMMITS:
            if repo:
                activity = self.github.get_commit_activity(owner, repo)
                if activity:
                    # 取最近4周提交总数
                    recent = activity[-4:] if len(activity) >= 4 else activity
                    return sum(week.get("total", 0) for week in recent)
            else:
                # 使用 dev_summary 汇总多个仓库
                repos = params.get("repos", [])
                summary = self.github.get_dev_summary(owner, repos)
                if summary:
                    return summary.get("commits_last_4_weeks")
            return None

        elif dt == DataType.CONTRIBUTORS:
            if repo:
                contributors = self.github.get_contributors(owner, repo)
                if contributors:
                    return len(contributors)
            else:
                repos = params.get("repos", [])
                summary = self.github.get_dev_summary(owner, repos)
                if summary:
                    return summary.get("active_contributors")
            return None

        return None
