"""Phase 0 数据模型 — Pydantic 校验"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ApiSource(str, Enum):
    DEFILLAMA = "defillama"
    COINGECKO = "coingecko"
    DUNE = "dune"
    SNAPSHOT = "snapshot"
    GITHUB = "github"


class DataType(str, Enum):
    TVL = "tvl"
    REVENUE = "revenue"
    FEES = "fees"
    PRICE = "price"
    FDV = "fdv"
    MARKET_CAP = "market_cap"
    CIRCULATING_SUPPLY = "circulating_supply"
    TOTAL_SUPPLY = "total_supply"
    DAU = "dau"
    VOLUME = "volume"
    PROPOSALS = "proposals"
    VOTING_RATE = "voting_rate"
    COMMITS = "commits"
    CONTRIBUTORS = "contributors"
    TOKEN_UNLOCK = "token_unlock"


class LocationType(str, Enum):
    PARAGRAPH = "paragraph"
    TABLE_CELL = "table_cell"


class DataPoint(BaseModel):
    """LLM 识别出的单个可更新数据点"""
    original_text: str = Field(description="文档中的原始文本片段")
    data_type: DataType
    project_name: str = Field(description="项目名称")
    api_source: ApiSource
    api_params: dict = Field(default_factory=dict, description="API 调用参数，如 slug/coin_id")
    location_type: LocationType = LocationType.PARAGRAPH
    paragraph_index: int | None = Field(default=None, description="段落索引")
    table_index: int | None = Field(default=None, description="表格索引")
    row_index: int | None = Field(default=None, description="表格行索引")
    cell_index: int | None = Field(default=None, description="表格单元格索引")
    confidence: Confidence = Confidence.HIGH


class ChangeRecord(BaseModel):
    """单个数据点的变更记录"""
    data_type: DataType
    data_type_label: str = Field(description="中文数据类型名称")
    original_text: str
    old_value: str
    new_value: str
    formatted_new_text: str = Field(description="替换后的完整文本")
    change_pct: float | None = Field(default=None, description="变化百分比")
    is_significant: bool = Field(default=False, description="是否显著变化 (>20%)")
    api_source: ApiSource
    data_timestamp: datetime = Field(default_factory=datetime.utcnow)
    project_name: str = ""


class SkippedRecord(BaseModel):
    """未更新的数据点记录"""
    original_text: str
    reason: str
    data_type: DataType | None = None


class RefreshResult(BaseModel):
    """整体刷新结果"""
    input_file: str
    output_file: str
    total_identified: int = 0
    total_updated: int = 0
    total_skipped: int = 0
    changes: list[ChangeRecord] = Field(default_factory=list)
    skipped: list[SkippedRecord] = Field(default_factory=list)
    significant_changes: list[ChangeRecord] = Field(default_factory=list)
    refresh_time: datetime = Field(default_factory=datetime.utcnow)


# 数据类型中文标签映射
DATA_TYPE_LABELS: dict[DataType, str] = {
    DataType.TVL: "TVL",
    DataType.REVENUE: "协议收入",
    DataType.FEES: "手续费",
    DataType.PRICE: "代币价格",
    DataType.FDV: "FDV",
    DataType.MARKET_CAP: "流通市值",
    DataType.CIRCULATING_SUPPLY: "流通供给量",
    DataType.TOTAL_SUPPLY: "总供给量",
    DataType.DAU: "日活跃地址",
    DataType.VOLUME: "交易量",
    DataType.PROPOSALS: "治理提案数",
    DataType.VOTING_RATE: "投票参与率",
    DataType.COMMITS: "代码提交",
    DataType.CONTRIBUTORS: "贡献者数",
    DataType.TOKEN_UNLOCK: "代币解锁",
}
