"""测试 Phase 0 数据模型"""
import pytest
from datetime import datetime
from src.phase0.models import (
    DataPoint, ChangeRecord, SkippedRecord, RefreshResult,
    DataType, ApiSource, Confidence, LocationType, DATA_TYPE_LABELS,
)


class TestEnums:
    def test_data_type_values(self):
        assert DataType.TVL.value == "tvl"
        assert DataType.PRICE.value == "price"
        assert DataType.CONTRIBUTORS.value == "contributors"

    def test_api_source_values(self):
        assert ApiSource.DEFILLAMA.value == "defillama"
        assert ApiSource.COINGECKO.value == "coingecko"
        assert ApiSource.DUNE.value == "dune"

    def test_confidence_values(self):
        assert Confidence.HIGH.value == "high"
        assert Confidence.MEDIUM.value == "medium"
        assert Confidence.LOW.value == "low"

    def test_data_type_labels_complete(self):
        """每个 DataType 都有中文标签"""
        for dt in DataType:
            assert dt in DATA_TYPE_LABELS, f"{dt} 缺少中文标签"


class TestDataPoint:
    def test_create_minimal(self):
        dp = DataPoint(
            original_text="$0.24",
            data_type=DataType.PRICE,
            project_name="Cardano",
            api_source=ApiSource.COINGECKO,
        )
        assert dp.confidence == Confidence.HIGH  # default
        assert dp.api_params == {}
        assert dp.paragraph_index is None

    def test_create_full(self, sample_data_point):
        assert sample_data_point.original_text == "TVL为$1.4亿"
        assert sample_data_point.data_type == DataType.TVL
        assert sample_data_point.api_params["slug"] == "cardano"
        assert sample_data_point.paragraph_index == 11

    def test_table_location(self):
        dp = DataPoint(
            original_text="$0.24",
            data_type=DataType.PRICE,
            project_name="Test",
            api_source=ApiSource.COINGECKO,
            location_type=LocationType.TABLE_CELL,
            table_index=2,
            row_index=1,
            cell_index=1,
        )
        assert dp.location_type == LocationType.TABLE_CELL
        assert dp.table_index == 2


class TestChangeRecord:
    def test_significant_change(self):
        cr = ChangeRecord(
            data_type=DataType.TVL,
            data_type_label="TVL",
            original_text="$4.2B",
            old_value="$4.2B",
            new_value="$3.1B",
            formatted_new_text="$3.1B",
            change_pct=-26.2,
            is_significant=True,
            api_source=ApiSource.DEFILLAMA,
        )
        assert cr.is_significant is True
        assert cr.change_pct == -26.2

    def test_non_significant_change(self, sample_change_record):
        assert sample_change_record.is_significant is False
        assert sample_change_record.change_pct == -5.0


class TestRefreshResult:
    def test_defaults(self):
        r = RefreshResult(input_file="in.docx", output_file="out.docx")
        assert r.total_identified == 0
        assert r.total_updated == 0
        assert r.changes == []
        assert r.skipped == []
        assert isinstance(r.refresh_time, datetime)

    def test_with_data(self, sample_change_record):
        r = RefreshResult(
            input_file="in.docx",
            output_file="out.docx",
            total_identified=10,
            total_updated=8,
            total_skipped=2,
            changes=[sample_change_record],
        )
        assert r.total_identified == 10
        assert len(r.changes) == 1
