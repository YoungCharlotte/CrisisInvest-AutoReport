"""Phase 0 测试共享 fixtures"""
import os
import pytest
from docx import Document
from src.phase0.models import (
    DataPoint, ChangeRecord, SkippedRecord,
    DataType, ApiSource, Confidence, LocationType, DATA_TYPE_LABELS,
)


@pytest.fixture
def sample_data_point():
    """标准 high 置信度数据点"""
    return DataPoint(
        original_text="TVL为$1.4亿",
        data_type=DataType.TVL,
        project_name="Cardano",
        api_source=ApiSource.DEFILLAMA,
        api_params={"slug": "cardano"},
        location_type=LocationType.PARAGRAPH,
        paragraph_index=11,
        confidence=Confidence.HIGH,
    )


@pytest.fixture
def sample_data_points():
    """一组覆盖不同置信度和来源的数据点"""
    return [
        DataPoint(
            original_text="当前价格$0.24",
            data_type=DataType.PRICE,
            project_name="Cardano",
            api_source=ApiSource.COINGECKO,
            api_params={"coin_id": "cardano"},
            confidence=Confidence.HIGH,
        ),
        DataPoint(
            original_text="FDV约$108亿",
            data_type=DataType.FDV,
            project_name="Cardano",
            api_source=ApiSource.COINGECKO,
            api_params={"coin_id": "cardano"},
            confidence=Confidence.HIGH,
        ),
        DataPoint(
            original_text="贡献者约672人",
            data_type=DataType.CONTRIBUTORS,
            project_name="Cardano",
            api_source=ApiSource.GITHUB,
            api_params={"owner": "input-output-hk", "repo": "cardano-node"},
            confidence=Confidence.MEDIUM,
        ),
        DataPoint(
            original_text="DRep共1,532个",
            data_type=DataType.PROPOSALS,
            project_name="Cardano",
            api_source=ApiSource.DUNE,
            api_params={},
            confidence=Confidence.LOW,
        ),
    ]


@pytest.fixture
def sample_change_record():
    return ChangeRecord(
        data_type=DataType.TVL,
        data_type_label="TVL",
        original_text="TVL为$1.4亿",
        old_value="TVL为$1.4亿",
        new_value="$1.33亿",
        formatted_new_text="TVL为$1.33亿",
        change_pct=-5.0,
        is_significant=False,
        api_source=ApiSource.DEFILLAMA,
        project_name="Cardano",
    )


@pytest.fixture
def simple_docx(tmp_path):
    """创建一个包含段落和表格的简单 docx 测试文件"""
    path = str(tmp_path / "test.docx")
    doc = Document()
    doc.add_paragraph("Cardano 投资分析报告")
    doc.add_paragraph("当前价格$0.24，市值约$87亿，FDV约$108亿")
    doc.add_paragraph("TVL为$1.4亿，年化手续费约$500万")
    doc.add_paragraph("截至2026年3月数据")

    table = doc.add_table(rows=3, cols=2)
    table.rows[0].cells[0].text = "指标"
    table.rows[0].cells[1].text = "数值"
    table.rows[1].cells[0].text = "价格"
    table.rows[1].cells[1].text = "$0.24"
    table.rows[2].cells[0].text = "TVL"
    table.rows[2].cells[1].text = "$1.4亿"

    doc.save(path)
    return path
