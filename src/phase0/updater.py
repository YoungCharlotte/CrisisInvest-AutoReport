"""Step 4: 数据比对与更新 — 对比新旧数据，生成变更清单"""
from __future__ import annotations

import re
from datetime import datetime
from src.phase0.models import (
    DataPoint, ChangeRecord, SkippedRecord, DataType,
    Confidence, DATA_TYPE_LABELS,
)
from src.phase0.formatter import format_value, extract_number
from src.phase0.fetcher import DataFetcher

SIGNIFICANT_CHANGE_THRESHOLD = 0.20  # 20%


def process_data_points(
    data_points: list[DataPoint],
    fetcher: DataFetcher,
) -> tuple[list[ChangeRecord], list[SkippedRecord]]:
    """处理所有数据点：拉取新数据、比对、生成变更记录

    Returns:
        (changes, skipped) — 变更列表与跳过列表
    """
    changes: list[ChangeRecord] = []
    skipped: list[SkippedRecord] = []

    for dp in data_points:
        # 跳过低置信度
        if dp.confidence == Confidence.LOW:
            skipped.append(SkippedRecord(
                original_text=dp.original_text,
                reason="置信度 low，无法匹配到已接入 API",
                data_type=dp.data_type,
            ))
            continue

        # 拉取新数据
        new_value = fetcher.fetch(dp)
        if new_value is None:
            skipped.append(SkippedRecord(
                original_text=dp.original_text,
                reason="API 返回空值，保留原数据",
                data_type=dp.data_type,
            ))
            continue

        # 提取旧数值
        old_number = extract_number(dp.original_text)

        # 格式化新值
        formatted = format_value(new_value, dp.data_type, dp.original_text)

        # 计算变化幅度
        change_pct = None
        is_significant = False
        if old_number and old_number != 0:
            change_pct = (new_value - old_number) / abs(old_number)
            is_significant = abs(change_pct) > SIGNIFICANT_CHANGE_THRESHOLD

        # 构建替换后的完整文本
        formatted_new_text = _build_replacement_text(dp.original_text, formatted)

        changes.append(ChangeRecord(
            data_type=dp.data_type,
            data_type_label=DATA_TYPE_LABELS.get(dp.data_type, dp.data_type.value),
            original_text=dp.original_text,
            old_value=dp.original_text,
            new_value=formatted,
            formatted_new_text=formatted_new_text,
            change_pct=round(change_pct * 100, 1) if change_pct is not None else None,
            is_significant=is_significant,
            api_source=dp.api_source,
            data_timestamp=datetime.utcnow(),
            project_name=dp.project_name,
        ))

    return changes, skipped


def _build_replacement_text(original: str, new_value_str: str) -> str:
    """将原文中的数值替换为新值，保持上下文不变

    例：原文 "TVL 为 $4.2B"，新值 "$3.8B" → "TVL 为 $3.8B"
    """
    # 尝试匹配原文中的数值模式
    patterns = [
        r"\$[\d,]+\.?\d*\s*(?:万亿|亿|万|[TBMKtbmk](?:illion|illion)?)?",
        r"[\d,]+\.?\d*\s*(?:万亿|亿|万)\s*(?:美元|人民币|枚|个|次|人|家)?",
        r"[\d,]+\.?\d*\s*[TBMKtbmk](?:illion|illion)?",
        r"[\d,]+\.?\d*\s*%",
        r"\$[\d,]+\.?\d*",
        r"[\d,]+\.?\d*",
    ]

    for pattern in patterns:
        match = re.search(pattern, original)
        if match:
            return original[:match.start()] + new_value_str + original[match.end():]

    # 如果无法定位，直接返回新值
    return new_value_str


def update_date_references(text: str, new_date: datetime | None = None) -> str:
    """更新文本中的时间引用

    例："截至2026年3月" → "截至2026年4月4日"
    """
    if new_date is None:
        new_date = datetime.utcnow()

    date_str = f"{new_date.year}年{new_date.month}月{new_date.day}日"

    # 中文日期
    text = re.sub(
        r"截至\s*\d{4}年\d{1,2}月(?:\d{1,2}日)?",
        f"截至{date_str}",
        text,
    )

    # 英文日期格式
    en_date = new_date.strftime("%B %d, %Y")
    text = re.sub(
        r"as of \w+ \d{1,2},?\s*\d{4}",
        f"as of {en_date}",
        text,
        flags=re.IGNORECASE,
    )

    return text
