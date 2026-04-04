"""测试数据拉取模块 — 去重与分发逻辑"""
import pytest
from unittest.mock import MagicMock, patch
from src.phase0.fetcher import DataFetcher
from src.phase0.models import DataPoint, DataType, ApiSource, Confidence


class TestFetcherDedup:
    """测试 API 调用去重"""

    def _make_dp(self, text, dt, source, params):
        return DataPoint(
            original_text=text,
            data_type=dt,
            project_name="Test",
            api_source=source,
            api_params=params,
            confidence=Confidence.HIGH,
        )

    def test_same_params_deduped(self):
        """相同参数的请求只调用一次 API"""
        fetcher = DataFetcher()
        fetcher.coingecko = MagicMock()
        fetcher.coingecko.get_current_price.return_value = 0.25

        dp1 = self._make_dp("$0.24", DataType.PRICE, ApiSource.COINGECKO, {"coin_id": "cardano"})
        dp2 = self._make_dp("价格$0.24", DataType.PRICE, ApiSource.COINGECKO, {"coin_id": "cardano"})

        v1 = fetcher.fetch(dp1)
        v2 = fetcher.fetch(dp2)

        assert v1 == 0.25
        assert v2 == 0.25
        fetcher.coingecko.get_current_price.assert_called_once()

    def test_different_params_not_deduped(self):
        """不同参数的请求分别调用"""
        fetcher = DataFetcher()
        fetcher.coingecko = MagicMock()
        fetcher.coingecko.get_current_price.return_value = 0.25

        dp1 = self._make_dp("$0.24", DataType.PRICE, ApiSource.COINGECKO, {"coin_id": "cardano"})
        dp2 = self._make_dp("$3000", DataType.PRICE, ApiSource.COINGECKO, {"coin_id": "ethereum"})

        fetcher.fetch(dp1)
        fetcher.fetch(dp2)

        assert fetcher.coingecko.get_current_price.call_count == 2

    def test_different_types_not_deduped(self):
        """相同来源但不同数据类型不去重"""
        fetcher = DataFetcher()
        fetcher.coingecko = MagicMock()
        fetcher.coingecko.get_current_price.return_value = 0.25
        fetcher.coingecko.get_fdv.return_value = 11e9

        dp1 = self._make_dp("$0.24", DataType.PRICE, ApiSource.COINGECKO, {"coin_id": "cardano"})
        dp2 = self._make_dp("$108亿", DataType.FDV, ApiSource.COINGECKO, {"coin_id": "cardano"})

        fetcher.fetch(dp1)
        fetcher.fetch(dp2)

        fetcher.coingecko.get_current_price.assert_called_once()
        fetcher.coingecko.get_fdv.assert_called_once()


class TestFetcherDispatch:
    """测试分发到正确的 API 客户端"""

    def _make_dp(self, dt, source, params):
        return DataPoint(
            original_text="test",
            data_type=dt,
            project_name="Test",
            api_source=source,
            api_params=params,
            confidence=Confidence.HIGH,
        )

    def test_defillama_tvl(self):
        fetcher = DataFetcher()
        fetcher.defillama = MagicMock()
        fetcher.defillama.get_tvl_auto.return_value = 1.4e8
        dp = self._make_dp(DataType.TVL, ApiSource.DEFILLAMA, {"slug": "cardano"})
        assert fetcher.fetch(dp) == 1.4e8
        fetcher.defillama.get_tvl_auto.assert_called_once_with("cardano")

    def test_coingecko_price(self):
        fetcher = DataFetcher()
        fetcher.coingecko = MagicMock()
        fetcher.coingecko.get_current_price.return_value = 0.25
        dp = self._make_dp(DataType.PRICE, ApiSource.COINGECKO, {"coin_id": "cardano"})
        assert fetcher.fetch(dp) == 0.25

    def test_github_contributors(self):
        fetcher = DataFetcher()
        fetcher.github = MagicMock()
        fetcher.github.get_contributors.return_value = [{"a": 1}] * 99
        dp = self._make_dp(DataType.CONTRIBUTORS, ApiSource.GITHUB,
                           {"owner": "input-output-hk", "repo": "cardano-node"})
        assert fetcher.fetch(dp) == 99

    def test_missing_params_returns_none(self):
        fetcher = DataFetcher()
        dp = self._make_dp(DataType.TVL, ApiSource.DEFILLAMA, {})  # no slug
        assert fetcher.fetch(dp) is None

    def test_exception_returns_none(self):
        fetcher = DataFetcher()
        fetcher.coingecko = MagicMock()
        fetcher.coingecko.get_current_price.side_effect = Exception("API error")
        dp = self._make_dp(DataType.PRICE, ApiSource.COINGECKO, {"coin_id": "cardano"})
        assert fetcher.fetch(dp) is None
