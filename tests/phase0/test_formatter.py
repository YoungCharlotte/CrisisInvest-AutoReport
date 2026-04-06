"""测试数值格式化与提取"""
import pytest
from src.phase0.formatter import format_value, extract_number, _detect_style
from src.phase0.models import DataType


class TestExtractNumber:
    """从文本中提取数值"""

    @pytest.mark.parametrize("text,expected", [
        ("TVL $4.2B", 4.2e9),
        ("$120M", 120e6),
        ("$1,234,567", 1234567),
        ("12.3%", 12.3),
        ("7.53亿枚", 7.53e8),
        ("12.3万", 123000),
        ("$0.24", 0.24),
        ("45B", 45e9),
        ("3,600万", 3600e4),
        ("$1.4亿", 1.4e8),
        ("25,000", 25000),
    ])
    def test_basic_extraction(self, text, expected):
        result = extract_number(text)
        assert result is not None, f"Failed to extract from: {text}"
        assert abs(result - expected) / max(abs(expected), 1) < 0.01, \
            f"'{text}': got {result}, expected {expected}"

    def test_no_number(self):
        assert extract_number("no numbers here") is None

    def test_empty_string(self):
        assert extract_number("") is None

    @pytest.mark.parametrize("text", [
        "$0.10-0.17",  # 范围值取第一个
        "-43%",        # 负数
    ])
    def test_edge_cases_return_something(self, text):
        result = extract_number(text)
        assert result is not None


class TestDetectStyle:
    """检测数值风格"""

    def test_dollar_prefix(self):
        s = _detect_style("$4.2B")
        assert s["currency_prefix"] == "$"
        assert s["unit"] == "B"
        assert s["precision"] == 1

    def test_chinese_unit(self):
        s = _detect_style("42亿美元")
        assert s["unit"] == "亿"
        assert s["currency_suffix"] == "美元"

    def test_percentage(self):
        s = _detect_style("12.35%")
        assert s["precision"] == 2

    def test_no_decimal(self):
        s = _detect_style("$87亿")
        assert s["precision"] == 0

    def test_precision_not_tricked_by_year(self):
        """不被年份 2020.5 干扰，应检测到 $1.234 的精度"""
        s = _detect_style("项目成立于2020.5年，TVL $1.234B")
        assert s["precision"] == 3


class TestFormatValue:
    """格式化数值"""

    @pytest.mark.parametrize("value,dt,original,expected_contains", [
        (3.8e9, DataType.TVL, "$4.2B", "$3.8B"),
        (6.8, DataType.PRICE, "$7.2", "$6.8"),
        (1.33e8, DataType.TVL, "$1.4亿", "$1.3亿"),  # 原文精度1位 → 1.3亿
        (45e9, DataType.TOTAL_SUPPLY, "45B", "45"),
    ])
    def test_format_preserves_style(self, value, dt, original, expected_contains):
        result = format_value(value, dt, original)
        assert expected_contains in result, \
            f"format_value({value}, {dt}, '{original}') = '{result}', expected '{expected_contains}'"

    def test_none_value_returns_original(self):
        result = format_value(None, DataType.TVL, "原始文本")
        assert result == "原始文本"

    def test_large_number_auto_unit(self):
        """大数自动选择单位"""
        result = format_value(3.5e9, DataType.TVL, "some TVL value")
        assert "B" in result or "亿" in result
