# Phase 0 技术架构文档

> 版本：v0.1 | 日期：2026-04-05 | 状态：已完成

---

## 1. 系统架构总览

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLI 层 (cli.py)                         │
│                  autoreport refresh --input X.docx              │
└──────────────────────────┬──────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│                    Phase 0 管道 (src/phase0/)                    │
│                                                                  │
│  ┌──────────┐  ┌───────────┐  ┌─────────┐  ┌─────────┐  ┌────┐ │
│  │  Step 1   │→│  Step 2    │→│ Step 3   │→│ Step 4   │→│ S5  │ │
│  │ docx解析  │  │ LLM识别   │  │ 数据拉取 │  │ 比对更新 │  │回写 │ │
│  │          │  │           │  │          │  │          │  │    │ │
│  │ docx_    │  │identifier │  │ fetcher  │  │ updater  │  │docx│ │
│  │ parser   │  │    .py    │  │   .py    │  │   .py    │  │writ│ │
│  │   .py    │  │           │  │          │  │          │  │er  │ │
│  └──────────┘  └───────────┘  └────┬─────┘  └──────┬───┘  └──┬─┘ │
│                                    │         formatter.py   changelog│
│                                    │                        .py     │
└────────────────────────────────────┼────────────────────────────────┘
                                     │
┌────────────────────────────────────▼────────────────────────────┐
│                    数据源层 (src/data_sources/)                   │
│                                                                  │
│  ┌───────────┐ ┌──────────┐ ┌──────┐ ┌──────────┐ ┌──────────┐ │
│  │ DeFiLlama │ │CoinGecko │ │ Dune │ │ Snapshot │ │  GitHub  │ │
│  │  Client   │ │  Client  │ │Client│ │  Client  │ │  Client  │ │
│  └─────┬─────┘ └────┬─────┘ └──┬───┘ └────┬─────┘ └────┬─────┘ │
└────────┼────────────┼──────────┼──────────┼────────────┼────────┘
         │            │          │          │            │
┌────────▼────────────▼──────────▼──────────▼────────────▼────────┐
│                   缓存层 (src/cache/cache_manager.py)            │
│               文件级 TTL 缓存 → data/cache/                       │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. 模块职责与数据流

### Step 1: 文档解析 (`docx_parser.py`)

**输入：** `.docx` 文件路径
**输出：** `ParsedDocument`（段落列表 + 表格单元格列表 + 全文文本）

- 使用 `python-docx` 读取文档
- 遍历所有段落和表格，提取文本并记录位置索引
- 兼容 Google Docs 导出的 SDT（Structured Document Tags）格式
- 当 `paragraph.text` 为空时，回退到 XML `w:t` 节点直接提取

**关键数据结构：**
```python
@dataclass
class TextBlock:
    text: str
    location_type: str          # "paragraph" | "table_cell"
    paragraph_index: int        # 段落在文档中的索引
    table_index: int = -1       # 表格索引（仅 table_cell）
    row_index: int = -1         # 行索引
    cell_index: int = -1        # 单元格索引
```

### Step 2: LLM 数据点识别 (`identifier.py`)

**输入：** `ParsedDocument` 的全文文本
**输出：** `List[DataPoint]`

- 将带位置索引的文档文本送入 Claude，指令识别所有可通过已接入 API 获取实时数据的定量数据点
- LLM 输出结构化 JSON 数组，每个元素包含原始文本、数据类型、项目名、API 来源、调用参数、置信度
- System Prompt 内置严格的排除规则（比率、范围、历史数据、单位成本等不可替换）

**置信度分级逻辑：**
- **high** — 数据类型明确，项目名可确定，API 端点直接对应
- **medium** — 数据类型可识别但项目名需推断，或可能来自多个 API
- **low** — 数据类型模糊或无法匹配到已接入 API

### Step 3: 数据拉取 (`fetcher.py`)

**输入：** `List[DataPoint]`
**输出：** 各数据点对应的实时数值

- `DataFetcher` 统一调度 5 个 API 客户端
- 内置请求去重：`(api_source, data_type, api_params)` 元组作为缓存键
- 每个客户端独立处理限速和错误，返回 `None` 表示获取失败
- 底层客户端均先查 `CacheManager`，TTL 内直接返回缓存值

**各平台路由：**

| DataPoint.api_source | 调用客户端 | 主要参数 |
|---------------------|-----------|---------|
| DEFILLAMA | DefiLlamaClient | slug |
| COINGECKO | CoinGeckoClient | coin_id |
| DUNE | DuneClient | query_id, params |
| SNAPSHOT | SnapshotClient | space_id |
| GITHUB | GitHubClient | owner, repo |

### Step 4: 数据比对与更新 (`updater.py` + `formatter.py`)

**输入：** `List[DataPoint]` + 各数据点的新值
**输出：** `(List[ChangeRecord], List[SkippedRecord])`

**updater.py 流程：**
1. 过滤掉 `confidence == LOW` 的数据点
2. 对每个数据点调用 `fetcher.fetch()` 获取新值
3. 通过 `formatter.extract_number()` 从原始文本提取旧数值
4. 通过 `formatter.format_value()` 将新值格式化为原文风格
5. 计算变化百分比，>20% 标记为显著变化
6. 构建替换文本（`_build_replacement_text()`），用正则定位原文中的数值部分

**formatter.py 格式化引擎：**
- `_detect_style()` — 从原始文本检测货币前缀（$, ¥）、单位后缀（B, M, K, 万, 亿）、小数精度、正负号
- `_apply_style()` — 按检测到的风格格式化新值，自动缩放单位
- 支持 15+ 种数值模式的双向解析（文本 ↔ 数值）

### Step 5: 文档回写 (`docx_writer.py` + `changelog.py`)

**docx_writer.py — 格式保持回写：**

核心挑战：docx 中一段文本可能被分割到多个 XML `<w:r>` 节点中，每个节点有独立格式。

**替换算法：**
1. 收集目标段落/单元格内所有 `w:t` 节点
2. 拼接全部文本，定位 `old_text` 的字符起止位置
3. 映射字符位置到对应的 `w:t` 节点索引
4. 单节点场景：直接字符串替换
5. 多节点场景：首节点写入新文本 + 截断，中间节点清空，末节点截断

**changelog.py — 更新日志：**
- 在文档末尾追加「数据更新日志」章节
- 包含：更新时间、版本号、变更明细表（旧值→新值+变化率+来源）、未更新项、显著变化提醒
- 采用原子写入（临时文件 + 移动）防止中断导致文档损坏

---

## 3. 缓存架构

### 两级缓存设计

```
┌─────────────────────────────────┐
│      DataFetcher 内存缓存        │  ← 单次刷新内去重，生命周期 = 一次 refresh 命令
│  key = (source, type, params)   │
└────────────────┬────────────────┘
                 │ miss
┌────────────────▼────────────────┐
│      CacheManager 文件缓存       │  ← 跨次调用持久化，TTL 按平台/类型配置
│  data/cache/{md5_hash}.json     │
│  存储格式: {timestamp, data}     │
└─────────────────────────────────┘
```

**TTL 配置（`config.py`）：**

| 数据类型 | TTL | 原因 |
|---------|-----|------|
| CoinGecko 价格 | 5 分钟 | 价格波动快，需要较新数据 |
| DeFiLlama TVL/Fee | 1 小时 | TVL 变化相对平稳 |
| Dune Analytics | 24 小时 | 链上聚合数据每日更新 |
| Snapshot | 6 小时 | 治理提案更新频率中等 |
| GitHub | 24 小时 | 开发数据按天统计 |

---

## 4. 错误处理策略

| 场景 | 处理方式 |
|------|---------|
| API 返回空值 | 记录为 SkippedRecord，保留原文数据 |
| API 请求超时/错误 | 捕获异常，日志记录，返回 None，管道继续 |
| LLM 返回非法 JSON | 尝试从 markdown 代码块提取，仍失败则返回空列表 |
| 数据点定位失败 | docx_writer 跳过该数据点，日志记录 |
| 文档写入中断 | changelog 使用原子写入保护文档完整性 |
| LLM 速率限制 | CLI 层指数退避重试（20s → 40s → 80s） |

---

## 5. 项目名映射机制

`config/project_mappings.json` 存储项目名到各平台标识符的静态映射：

```json
{
  "uniswap": {
    "defillama_slug": "uniswap",
    "coingecko_id": "uniswap",
    "github_org": "Uniswap",
    "github_repos": ["v3-core", "v3-periphery", "universal-router"],
    "snapshot_space": "uniswapgovernance.eth",
    "the_graph_subgraph_id": null
  }
}
```

LLM 识别出项目名后，系统通过此映射表获取各平台的准确标识符。对于未在映射表中的项目，各客户端提供 `search_*()` 模糊搜索方法作为回退。

DeFiLlama 客户端额外实现了智能 slug 变体回退（如 `uniswap` → `uniswap-v2` → `uniswap-v3` → `uniswap-finance`）。

---

## 6. 关键设计决策

### 6.1 为什么选择 XML 级别的文本替换？

`python-docx` 的高层 API（`paragraph.text = ...`）会丢失所有 run 级别的格式（字体、颜色、加粗等）。Phase 0 选择直接操作 XML `w:t` 节点，仅修改文本内容不触碰格式属性，实现真正的格式零损失。

### 6.2 为什么用 LLM 而不是正则做数据点识别？

- 正则无法理解语义（如区分"当前价格 $7.2"可更新 vs "每笔交易成本 $7.2"不可更新）
- 正则无法推断项目名归属（如上下文中提到多个项目时，判断某个 TVL 数据属于哪个项目）
- LLM 可以一次性输出结构化结果，包括 API 来源、调用参数、置信度评估

### 6.3 为什么 DataFetcher 有内存缓存 + 文件缓存两级？

- 文件缓存（CacheManager）：跨调用持久化，避免短时间内重复请求同一 API
- 内存缓存：同一次 refresh 中，多个数据点可能需要同一个 API 调用的不同字段（如 CoinGecko 的 `get_coin()` 同时返回价格、FDV、市值），去重避免浪费

---

## 7. Phase 1 复用路径

| 模块 | Phase 0 实现 | Phase 1 复用方式 |
|------|------------|----------------|
| 5 个 API 客户端 | 完整封装，含限速/缓存/错误处理 | 直接调用 |
| CacheManager | 文件级 TTL 缓存 | 完全复用 |
| project_mappings.json | 4 个项目的映射 | 扩展更多项目 |
| CoinGecko 限速队列 | 30 次/分钟滑动窗口 | 完全复用 |
| Dune 预算控制 | ≤5 次/操作 | 调整为 ≤10 次/分析 |
| formatter.py | 数值格式化引擎 | 报告生成时复用 |
| config.py | 环境变量 + 全局配置 | 扩展新配置项 |

---

*文档结束*
