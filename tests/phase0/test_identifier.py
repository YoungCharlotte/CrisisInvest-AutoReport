"""测试 LLM 数据点识别引擎 — 仅测试响应解析，不调用 LLM"""
import json
import pytest
from src.phase0.identifier import _parse_response
from src.phase0.models import DataType, ApiSource, Confidence


class TestParseResponse:
    """测试 LLM JSON 响应解析"""

    def _make_json(self, items):
        return json.dumps(items, ensure_ascii=False)

    def test_basic_parse(self):
        raw = self._make_json([{
            "original_text": "TVL为$1.4亿",
            "data_type": "tvl",
            "project_name": "Cardano",
            "api_source": "defillama",
            "api_params": {"slug": "cardano"},
            "confidence": "high",
        }])
        points = _parse_response(raw)
        assert len(points) == 1
        assert points[0].data_type == DataType.TVL
        assert points[0].confidence == Confidence.HIGH

    def test_case_insensitive_enums(self):
        """LLM 可能返回大写的枚举值"""
        raw = self._make_json([{
            "original_text": "$0.24",
            "data_type": "PRICE",
            "project_name": "Cardano",
            "api_source": "CoinGecko",
            "confidence": "HIGH",
        }])
        points = _parse_response(raw)
        assert len(points) == 1
        assert points[0].data_type == DataType.PRICE
        assert points[0].api_source == ApiSource.COINGECKO
        assert points[0].confidence == Confidence.HIGH

    def test_markdown_code_fence(self):
        """LLM 用 ```json 包裹的响应"""
        inner = self._make_json([{
            "original_text": "$108亿",
            "data_type": "fdv",
            "project_name": "Cardano",
            "api_source": "coingecko",
            "confidence": "high",
        }])
        raw = f"```json\n{inner}\n```"
        points = _parse_response(raw)
        assert len(points) == 1
        assert points[0].data_type == DataType.FDV

    def test_multiple_items(self):
        raw = self._make_json([
            {"original_text": "$0.24", "data_type": "price",
             "project_name": "A", "api_source": "coingecko", "confidence": "high"},
            {"original_text": "$87亿", "data_type": "market_cap",
             "project_name": "A", "api_source": "coingecko", "confidence": "high"},
            {"original_text": "672人", "data_type": "contributors",
             "project_name": "A", "api_source": "github", "confidence": "medium"},
        ])
        points = _parse_response(raw)
        assert len(points) == 3

    def test_invalid_item_skipped(self):
        """无效数据点应被跳过，不影响其他有效项"""
        raw = self._make_json([
            {"original_text": "$0.24", "data_type": "price",
             "project_name": "A", "api_source": "coingecko", "confidence": "high"},
            {"original_text": "bad", "data_type": "INVALID_TYPE",
             "project_name": "A", "api_source": "coingecko", "confidence": "high"},
        ])
        points = _parse_response(raw)
        assert len(points) == 1

    def test_empty_response(self):
        assert _parse_response("[]") == []

    def test_malformed_json(self):
        assert _parse_response("not json at all") == []

    def test_json_embedded_in_text(self):
        """LLM 在 JSON 前后加了解释文字"""
        inner = self._make_json([{
            "original_text": "$0.24",
            "data_type": "price",
            "project_name": "Cardano",
            "api_source": "coingecko",
            "confidence": "high",
        }])
        raw = f"以下是识别结果：\n{inner}\n\n共识别1个数据点。"
        points = _parse_response(raw)
        assert len(points) == 1

    def test_default_values(self):
        """缺少可选字段时使用默认值"""
        raw = self._make_json([{
            "original_text": "$0.24",
            "data_type": "price",
            "project_name": "Cardano",
            "api_source": "coingecko",
        }])
        points = _parse_response(raw)
        assert len(points) == 1
        assert points[0].confidence == Confidence.MEDIUM  # default
        assert points[0].paragraph_index is None
