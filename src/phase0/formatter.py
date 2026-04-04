"""数值格式化 — 保留原文的数值表达风格"""
from __future__ import annotations

import re
from src.phase0.models import DataType


def format_value(value: float | int, data_type: DataType, original_text: str) -> str:
    """根据数据类型和原文风格格式化数值

    规则:
    - 金额(大): 保留原文单位 ($X.XB / X亿美元)
    - 金额(小): 千分位分隔
    - 百分比: 保留原文精度
    - 数量: 保留原文单位 (K/万/亿)
    """
    if value is None:
        return original_text

    # 检测原文的数值表达风格
    style = _detect_style(original_text)
    return _apply_style(value, style, data_type)


def _detect_style(text: str) -> dict:
    """检测原文的数值风格"""
    style = {
        "currency_prefix": "",
        "currency_suffix": "",
        "unit": "",
        "precision": 1,
        "sign_prefix": "",
    }

    # 货币前缀
    if "$" in text:
        style["currency_prefix"] = "$"
    elif "¥" in text:
        style["currency_prefix"] = "¥"

    # 货币后缀
    if "美元" in text:
        style["currency_suffix"] = "美元"

    # 大数单位
    if "B" in text and re.search(r"[\d.]+\s*B", text):
        style["unit"] = "B"
    elif "M" in text and re.search(r"[\d.]+\s*M", text):
        style["unit"] = "M"
    elif "K" in text and re.search(r"[\d.]+\s*K", text):
        style["unit"] = "K"
    elif "万亿" in text:
        style["unit"] = "万亿"
    elif "亿" in text:
        style["unit"] = "亿"
    elif "万" in text:
        style["unit"] = "万"

    # 精度检测 — 从货币/单位数值中提取，避免被年份等干扰
    # 优先匹配 $X.XX 或 X.XX亿/万/B/M 格式
    precision_patterns = [
        r"\$[\d,]*(\d+)\.(\d+)",           # $1.234
        r"(\d+)\.(\d+)\s*(?:万亿|亿|万)",    # 1.4亿
        r"(\d+)\.(\d+)\s*[TBMKtbmk]",      # 1.4B
        r"(\d+)\.(\d+)\s*%",               # 12.3%
        r"(\d+)\.(\d+)",                    # 兜底：任意小数
    ]
    style["precision"] = 0
    for pat in precision_patterns:
        m = re.search(pat, text)
        if m:
            style["precision"] = len(m.group(m.lastindex))
            break

    # 正负号
    if text.strip().startswith("+"):
        style["sign_prefix"] = "+"
    elif text.strip().startswith("-"):
        style["sign_prefix"] = "-"

    return style


def _apply_style(value: float | int, style: dict, data_type: DataType) -> str:
    """按检测到的风格格式化数值"""
    unit = style["unit"]
    precision = style["precision"]

    # 按单位缩放
    if unit == "B":
        scaled = value / 1e9
    elif unit == "M":
        scaled = value / 1e6
    elif unit == "K":
        scaled = value / 1e3
    elif unit == "万亿":
        scaled = value / 1e12
    elif unit == "亿":
        scaled = value / 1e8
    elif unit == "万":
        scaled = value / 1e4
    else:
        scaled = value
        # 对大数自动选择单位
        if abs(value) >= 1e9 and data_type in _MONEY_TYPES:
            scaled = value / 1e9
            unit = "B"
            precision = max(precision, 1)
        elif abs(value) >= 1e6 and data_type in _MONEY_TYPES:
            scaled = value / 1e6
            unit = "M"
            precision = max(precision, 1)

    # 格式化数字
    if precision > 0:
        num_str = f"{scaled:,.{precision}f}"
    else:
        num_str = f"{scaled:,.0f}"

    # 百分比类型
    if data_type in (DataType.VOTING_RATE,):
        return f"{num_str}%"

    # 组装
    parts = []
    if style["currency_prefix"]:
        parts.append(style["currency_prefix"])
    parts.append(num_str)
    if unit:
        parts.append(unit)
    if style["currency_suffix"]:
        parts.append(style["currency_suffix"])

    return "".join(parts)


def extract_number(text: str) -> float | None:
    """从文本中提取数值"""
    # 去掉千分位逗号
    cleaned = text.replace(",", "")

    # 匹配带单位的数值
    patterns = [
        (r"([\d.]+)\s*万亿", 1e12),
        (r"([\d.]+)\s*亿", 1e8),
        (r"([\d.]+)\s*万", 1e4),
        (r"\$([\d.]+)\s*[Tt]", 1e12),
        (r"\$([\d.]+)\s*[Bb]", 1e9),
        (r"\$([\d.]+)\s*[Mm]", 1e6),
        (r"\$([\d.]+)\s*[Kk]", 1e3),
        (r"([\d.]+)\s*[Bb](?:illion)?", 1e9),
        (r"([\d.]+)\s*[Mm](?:illion)?", 1e6),
        (r"([\d.]+)\s*[Kk]", 1e3),
        (r"([\d.]+)\s*%", 1),  # 百分比保留原值
        (r"\$([\d.]+)", 1),
        (r"([\d.]+)", 1),
    ]

    for pattern, multiplier in patterns:
        match = re.search(pattern, cleaned)
        if match:
            try:
                return float(match.group(1)) * multiplier
            except ValueError:
                continue

    return None


_MONEY_TYPES = {
    DataType.TVL, DataType.REVENUE, DataType.FEES, DataType.PRICE,
    DataType.FDV, DataType.MARKET_CAP, DataType.VOLUME,
}
