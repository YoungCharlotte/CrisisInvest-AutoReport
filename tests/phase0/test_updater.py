"""测试数据比对与更新逻辑"""
import pytest
from unittest.mock import MagicMock
from src.phase0.updater import (
    process_data_points, _build_replacement_text, update_date_references,
)
from src.phase0.models import (
    DataPoint, DataType, ApiSource, Confidence,
)


class TestBuildReplacementText:
    """测试文本替换构建"""

    @pytest.mark.parametrize("original,new_val,expected", [
        ("TVL 为 $4.2B", "$3.8B", "TVL 为 $3.8B"),
        ("价格 $7.2", "$6.8", "价格 $6.8"),
        ("FDV约$108亿", "$111亿", "FDV约$111亿"),
        ("贡献者 672 人", "99", "贡献者 99 人"),
        ("12.3%", "15.6%", "15.6%"),
    ])
    def test_replace_preserves_context(self, original, new_val, expected):
        result = _build_replacement_text(original, new_val)
        assert result == expected, f"'{original}' + '{new_val}' -> '{result}', expected '{expected}'"


class TestUpdateDateReferences:
    """测试日期引用更新"""

    def test_chinese_date(self):
        from datetime import datetime
        text = "截至2026年3月的数据"
        result = update_date_references(text, datetime(2026, 4, 5))
        assert "截至2026年4月5日" in result

    def test_no_date(self):
        text = "没有日期的文本"
        result = update_date_references(text)
        assert result == text

    def test_multiple_dates(self):
        from datetime import datetime
        text = "截至2026年3月 和 截至2025年12月"
        result = update_date_references(text, datetime(2026, 4, 5))
        assert result.count("截至2026年4月5日") == 2


class TestProcessDataPoints:
    """测试完整的数据处理流程"""

    def _make_dp(self, text, dt, source, confidence=Confidence.HIGH, params=None):
        return DataPoint(
            original_text=text,
            data_type=dt,
            project_name="Test",
            api_source=source,
            api_params=params or {"slug": "test"},
            confidence=confidence,
        )

    def test_low_confidence_skipped(self):
        dp = self._make_dp("some data", DataType.TVL, ApiSource.DEFILLAMA, Confidence.LOW)
        fetcher = MagicMock()
        changes, skipped = process_data_points([dp], fetcher)
        assert len(changes) == 0
        assert len(skipped) == 1
        assert "low" in skipped[0].reason
        fetcher.fetch.assert_not_called()

    def test_api_returns_none_skipped(self):
        dp = self._make_dp("TVL $1.4B", DataType.TVL, ApiSource.DEFILLAMA)
        fetcher = MagicMock()
        fetcher.fetch.return_value = None
        changes, skipped = process_data_points([dp], fetcher)
        assert len(changes) == 0
        assert len(skipped) == 1
        assert "空值" in skipped[0].reason

    def test_successful_update(self):
        dp = self._make_dp("TVL $4.2B", DataType.TVL, ApiSource.DEFILLAMA)
        fetcher = MagicMock()
        fetcher.fetch.return_value = 3.8e9
        changes, skipped = process_data_points([dp], fetcher)
        assert len(changes) == 1
        assert len(skipped) == 0
        assert "$3.8B" in changes[0].new_value

    def test_significant_change_flagged(self):
        dp = self._make_dp("TVL $4.2B", DataType.TVL, ApiSource.DEFILLAMA)
        fetcher = MagicMock()
        fetcher.fetch.return_value = 3.0e9  # -28.6%
        changes, _ = process_data_points([dp], fetcher)
        assert len(changes) == 1
        assert changes[0].is_significant is True
        assert changes[0].change_pct < -20

    def test_small_change_not_flagged(self):
        dp = self._make_dp("TVL $4.2B", DataType.TVL, ApiSource.DEFILLAMA)
        fetcher = MagicMock()
        fetcher.fetch.return_value = 4.0e9  # -4.8%
        changes, _ = process_data_points([dp], fetcher)
        assert len(changes) == 1
        assert changes[0].is_significant is False

    def test_mixed_confidence_batch(self, sample_data_points):
        fetcher = MagicMock()
        fetcher.fetch.return_value = 100.0
        changes, skipped = process_data_points(sample_data_points, fetcher)
        # 1 low should be skipped
        low_skipped = [s for s in skipped if "low" in s.reason.lower()]
        assert len(low_skipped) == 1
