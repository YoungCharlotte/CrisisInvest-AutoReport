"""Step 2: LLM 驱动的数据点识别引擎"""
from __future__ import annotations

import json
import re
import anthropic
from src.config import ANTHROPIC_API_KEY, ANALYSIS_MODEL
from src.phase0.models import DataPoint, Confidence, ApiSource, DataType, LocationType
from src.phase0.docx_parser import ParsedDocument

SYSTEM_PROMPT = """你是一个专业的 Web3 投研数据分析助手。你的任务是从投研报告文本中识别所有可以通过 API 获取实时数据来**直接替换**的定量数据点。

你可以使用的 API 平台及其能返回的数据：
1. DeFiLlama — 协议/链的 TVL 绝对值（美元）、年化手续费总额、年化协议收入总额
2. CoinGecko — 代币当前价格、FDV、流通市值、流通量（枚数）、总供给量（枚数）
3. Dune Analytics — 日活跃地址数、链上日交易量
4. Snapshot — 治理提案数量、投票参与率
5. GitHub — 代码提交数、贡献者数量

=== 核心判断原则 ===

只有当 API 返回值可以**一对一直接替换**原文数值时，才标记为可更新。
如果原文数值需要多个 API 数据计算、或与 API 返回值的语义/单位不匹配，则必须排除。

=== 必须排除（标记为 low 或不输出）的数据类型 ===

1. **衍生/比率/占比指标**
   - "占全链 X%"、"占比 X%"、"市场份额 X%" → 需要分子÷分母计算，API 只能返回绝对值
   - "质押率 63%"、"staking ratio" → 需要质押量÷流通量计算
   - "MVRV -43%"、"NVT ratio"、"P/E"、"P/S" → 链上/金融分析指标，非单一 API 可返回

2. **单笔/单位成本 vs 总量混淆**
   - "每笔交易费 $0.10-0.17"、"单笔成本"、"gas fee per tx" → API 返回的是年化总费用，不是单笔
   - 必须区分：原文说的是"单笔"还是"总额"。只有明确为总额（如"年化手续费 $X"、"30日总收入"）才可替换

3. **历史固定数据**
   - 估值表/历史价格表中的数据（ICO 价格、各轮融资估值、历史高低点价格）
   - 明确标注了过去日期的数据（如"2024年Q3 TVL为..."）
   - 这些是事实记录，不应被当前数据覆盖

4. **范围/区间描述**
   - "$0.10-0.17"、"25,000-40,000" → 概括性描述区间，非精确可替换的单一数值
   - 除非上下文明确指向一个可查询的当前值

5. **描述性/定性引用的数值**
   - 用于类比、假设、情景分析的数值（如"假设 TVL 增长到 $5B"）
   - 作为论据引用的第三方研究数据

=== 可替换的数据（标记为 high/medium） ===

仅限以下类型，且原文数值与 API 返回值是同一语义：
- 当前价格（如"ADA 当前价格 $0.24"）→ CoinGecko price
- 当前 FDV（如"FDV 为 $108 亿"）→ CoinGecko fdv
- 当前流通市值（如"市值 $87 亿"）→ CoinGecko market_cap
- 流通量绝对值（如"流通量 36.07B 枚"）→ CoinGecko circulating_supply
- 总供给量绝对值（如"总供给 45B 枚"）→ CoinGecko total_supply
- TVL 绝对值（如"TVL 为 $1.4 亿"）→ DeFiLlama tvl
- 年化手续费/收入总额（如"年化手续费 $500 万"）→ DeFiLlama fees/revenue
- 贡献者数量（如"贡献者 672 人"）→ GitHub contributors
- 代码提交数（如"周均提交 45 次"）→ GitHub commits

=== original_text 要求 ===

original_text 必须精确到**包含数值的最小完整语句片段**，且必须能在原文中精确匹配。
例如：原文"当前价格$0.24 | 市值约$87亿 | FDV约$108亿"
→ 拆分为三个数据点："当前价格$0.24"、"市值约$87亿"、"FDV约$108亿"

=== 输出格式 ===

输出 JSON 数组，每个元素的字段：
- original_text: 包含数值的原始文本片段（精确匹配原文）
- data_type: 数据类型枚举值 (tvl/revenue/fees/price/fdv/market_cap/circulating_supply/total_supply/dau/volume/proposals/voting_rate/commits/contributors/token_unlock)
- project_name: 项目名称
- api_source: API 平台 (defillama/coingecko/dune/snapshot/github)
- api_params: API 调用参数
  - DeFiLlama: {"slug": "协议或链slug"}
  - CoinGecko: {"coin_id": "代币id"}
  - Dune: {"query_id": 查询ID}（不确定则留空）
  - Snapshot: {"space_id": "治理空间ID"}
  - GitHub: {"owner": "组织名", "repo": "仓库名"}
- location_type: "paragraph" 或 "table_cell"
- paragraph_index / table_index / row_index / cell_index: 位置索引
- confidence: 置信度 (high/medium/low)

只输出 JSON 数组，不要添加其他文字说明。"""


def identify_data_points(
    parsed_doc: ParsedDocument,
    project_mappings: dict | None = None,
) -> list[DataPoint]:
    """使用 LLM 识别文档中的可更新数据点"""
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # 构建带位置索引的文本
    indexed_text = _build_indexed_text(parsed_doc)

    # 如有已知映射，提供给 LLM 参考
    mapping_hint = ""
    if project_mappings:
        mapping_hint = f"\n\n已知的项目平台映射参考：\n{json.dumps(project_mappings, indent=2, ensure_ascii=False)}"

    user_message = f"""请识别以下投研报告中所有可通过 API 更新的定量数据点：

{indexed_text}{mapping_hint}"""

    response = client.messages.create(
        model=ANALYSIS_MODEL,
        max_tokens=8192,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    raw_text = response.content[0].text
    data_points = _parse_response(raw_text)
    return data_points


def _build_indexed_text(parsed_doc: ParsedDocument) -> str:
    """构建带位置标记的文本"""
    lines = []

    lines.append("=== 段落内容 ===")
    for block in parsed_doc.paragraphs:
        lines.append(f"[段落 {block.paragraph_index}] {block.text}")

    if parsed_doc.table_cells:
        lines.append("\n=== 表格内容 ===")
        for block in parsed_doc.table_cells:
            lines.append(
                f"[表格{block.table_index} 行{block.row_index} 列{block.cell_index}] {block.text}"
            )

    return "\n".join(lines)


def _parse_response(raw_text: str) -> list[DataPoint]:
    """解析 LLM 返回的 JSON"""
    # 去除 markdown 代码块
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)

    try:
        items = json.loads(text)
    except json.JSONDecodeError:
        # 尝试从文本中提取 JSON 数组
        match = re.search(r"\[.*\]", text, re.DOTALL)
        if match:
            try:
                items = json.loads(match.group())
            except json.JSONDecodeError:
                print("[Identifier] 无法解析 LLM 响应为 JSON")
                return []
        else:
            print("[Identifier] LLM 响应中未找到 JSON 数组")
            return []

    data_points = []
    for item in items:
        try:
            dp = DataPoint(
                original_text=item["original_text"],
                data_type=DataType(item["data_type"].lower()),
                project_name=item["project_name"],
                api_source=ApiSource(item["api_source"].lower()),
                api_params=item.get("api_params", {}),
                location_type=LocationType(item.get("location_type", "paragraph").lower()),
                paragraph_index=item.get("paragraph_index"),
                table_index=item.get("table_index"),
                row_index=item.get("row_index"),
                cell_index=item.get("cell_index"),
                confidence=Confidence(item.get("confidence", "medium").lower()),
            )
            data_points.append(dp)
        except (KeyError, ValueError) as e:
            print(f"[Identifier] 跳过无效数据点: {e}")
            continue

    return data_points
