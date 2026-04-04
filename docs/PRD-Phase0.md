# CrisisInvest AutoReport — 阶段 0 产品需求文档（PRD）

> 版本：v0.1 | 日期：2026-04-05 | 状态：已完成

---

## 1. 阶段定位

### 1.1 为什么需要阶段 0

阶段 1 的完整投研系统（15 维度分析 + Skill 模板 + LaTeX 排版 + 全量数据采集）工程量大、链路长。在投入全量开发之前，先用一个**最小可用管道**验证核心假设：

1. **MCP Server 数据通路是否畅通** — 5 个 API 平台能否稳定返回所需数据
2. **数据自动识别与替换是否可行** — 系统能否从非结构化文档中定位可更新的数据点
3. **端到端流程能否跑通** — docx 输入 → 数据刷新 → docx 输出

### 1.2 阶段 0 目标

- **输入**：一份用户上传的 `.docx` 格式 Web3 行业研究报告（可能由 AI 初稿生成，含网页抓取的非实时数据）
- **处理**：系统自动识别报告中可通过已接入 API 平台获取实时数据的数据点，通过 MCP Server 拉取最新数据并更新
- **输出**：一份数据已刷新的 `.docx` 报告，保留原始文档的格式与结构

### 1.3 与阶段 1 的关系

| 维度 | 阶段 0 | 阶段 1 |
|------|--------|--------|
| 输入 | 用户上传的 docx 报告 | 用户输入项目名/合约地址 |
| 分析引擎 | 无（不做新分析，仅刷新数据） | 15 维度全量分析 + 12 种估值方法 |
| 数据源 | 同阶段 1 的 5 个 API 平台 | 同左 + LLM 定性采集 |
| 输出格式 | docx（保持原格式） | LaTeX → PDF |
| LLM 用途 | 识别数据点 + 生成更新说明 | 定性采集 + 叙述生成 + 评分 |
| 复用到阶段 1 | MCP Server 集成层、缓存层、ID 映射机制 | — |

---

## 2. 核心流程

```
用户上传 .docx 文件
        ↓
[Step 1] 文档解析
  ├── 使用 python-docx 解析文档结构（段落、表格、文本框）
  └── 提取全部文本内容，保留段落/表格的位置索引
        ↓
[Step 2] 数据点识别（LLM 驱动）
  ├── 将文档文本送入 LLM，指令：
  │   "识别文中所有定量数据点（价格、TVL、市值、FDV、交易量、
  │    手续费收入、活跃地址数、GitHub 提交数、治理提案数据等），
  │    判断哪些可以通过以下 API 平台获取实时数据：
  │    DeFiLlama / CoinGecko / Dune Analytics / Snapshot / GitHub"
  ├── LLM 输出结构化 JSON：
  │   [{
  │     "original_text": "TVL 为 $4.2B",
  │     "data_type": "tvl",
  │     "project_name": "Uniswap",
  │     "api_source": "defillama",
  │     "api_endpoint": "/protocol/uniswap",
  │     "field": "tvl",
  │     "paragraph_index": 12,
  │     "confidence": "high"
  │   }]
  └── 用户可预览识别结果并确认/修正
        ↓
[Step 3] 实时数据拉取（MCP Server）
  ├── 根据识别结果，通过各平台 MCP Server 批量拉取最新数据
  ├── DeFiLlama MCP → TVL、手续费、收入
  ├── CoinGecko MCP → 价格、FDV、市值、流通量
  ├── Dune Analytics MCP → 链上活跃数据、交易量
  ├── Snapshot MCP → 治理提案、投票数据
  └── GitHub MCP → 开发活跃度、贡献者数据
        ↓
[Step 4] 数据比对与更新
  ├── 对比旧数据与新数据，生成变更清单
  ├── 对每个数据点：
  │   ├── 替换数值（如 "$4.2B" → "$3.8B"）
  │   ├── 更新时间标注（如 "截至2026年3月" → "截至2026年4月3日"）
  │   └── 若数据变化显著（>20%），标记提醒用户关注
  └── 生成数据更新摘要
        ↓
[Step 5] 文档回写与输出
  ├── 使用 python-docx 将更新后的数据写回原文档对应位置
  ├── 保留原始文档的所有格式（字体、颜色、加粗、表格样式等）
  ├── 在文档末尾附加「数据更新日志」章节：
  │   ├── 更新时间
  │   ├── 各数据点变更对比（旧值 → 新值）
  │   └── 数据来源与时间戳
  └── 输出：{原文件名}_updated_{date}.docx
```

---

## 3. 数据点识别规则

### 3.1 可识别的数据类型

系统能够识别并更新以下类型的数据点：

| 数据类型 | 识别模式示例 | API 来源 | MCP Server |
|---------|-------------|---------|------------|
| TVL | "TVL 为 $4.2B"、"总锁仓价值 42 亿美元" | DeFiLlama | defillama-mcp |
| 协议收入 | "年化收入 $120M"、"30 日手续费收入" | DeFiLlama | defillama-mcp |
| 代币价格 | "UNI 当前价格 $7.2"、"现价 7.2 美元" | CoinGecko | coingecko-mcp |
| FDV / 市值 | "完全稀释估值 $7.2B"、"流通市值" | CoinGecko | coingecko-mcp |
| 流通量 / 供给量 | "流通供给量 7.53 亿枚" | CoinGecko | coingecko-mcp |
| 日活跃地址 | "日活地址 12.3 万"、"DAU 123K" | Dune Analytics | dune-mcp |
| 链上交易量 | "24h 交易量 $2.1B" | Dune Analytics | dune-mcp |
| 治理提案数据 | "共 156 个提案"、"投票参与率 12%" | Snapshot | snapshot-mcp |
| GitHub 活跃度 | "周均提交 45 次"、"贡献者 128 人" | GitHub | github-mcp |
| 代币解锁 | "下一次解锁：2026年6月" | CoinGecko | coingecko-mcp |

### 3.2 识别置信度分级

| 置信度 | 定义 | 处理方式 |
|--------|------|---------|
| **high** | 数据类型明确，项目名可确定，API 端点直接对应 | 自动更新 |
| **medium** | 数据类型可识别但项目名需推断，或数据可能来自多个 API | 更新但标记供用户确认 |
| **low** | 数据类型模糊或无法匹配到已接入 API | 不更新，保留原值并在日志中说明 |

---

## 4. MCP Server 集成

### 4.1 架构选择

阶段 0 通过 MCP（Model Context Protocol）Server 与各数据平台交互。每个 API 平台对应一个 MCP Server，LLM 通过 MCP 工具调用实现数据拉取。

### 4.2 各平台 MCP Server 规格

#### DeFiLlama MCP Server
- **工具列表**：
  - `get_protocol_tvl(slug)` — 获取协议当前 TVL 及历史趋势
  - `get_protocol_fees(slug, period)` — 获取手续费/收入数据
  - `search_protocol(name)` — 模糊搜索协议 slug
- **无需认证**，直连 `https://api.llama.fi`

#### CoinGecko MCP Server
- **工具列表**：
  - `get_coin_data(coin_id)` — 获取价格、FDV、市值、流通量
  - `get_price_history(coin_id, days)` — 历史价格
  - `search_coin(query)` — 模糊搜索 coin id
- **认证**：免费 Demo API Key
- **限速**：内置请求队列，30 次/分钟

#### Dune Analytics MCP Server
- **工具列表**：
  - `get_query_results(query_id, params)` — 获取查询结果（优先缓存）
  - `execute_query(query_id, params)` — 执行新查询（消耗额度）
- **认证**：免费 API Key
- **预算控制**：单次文档刷新 ≤5 次 API 调用

#### Snapshot MCP Server
- **工具列表**：
  - `get_space_info(space_id)` — 治理空间基本信息
  - `get_proposals(space_id, limit)` — 提案列表
- **无需认证**，GraphQL 公开端点

#### GitHub MCP Server
- **工具列表**：
  - `get_commit_activity(owner, repo)` — 提交活跃度
  - `get_contributors(owner, repo)` — 贡献者数据
  - `get_releases(owner, repo)` — Release 历史
- **认证**：个人 Token

### 4.3 缓存策略

与阶段 1 一致：
- CoinGecko 价格：5 分钟
- DeFiLlama TVL/Fee：1 小时
- Dune Analytics：24 小时
- Snapshot：6 小时
- GitHub：24 小时

---

## 5. 文档处理技术方案

### 5.1 docx 解析与回写

```python
# 核心依赖
python-docx  # docx 读写，保留格式
```

**关键约束**：
- **格式保持**：更新数据时只修改 `run.text`，不改变 `run.font`、`run.bold` 等格式属性
- **表格处理**：遍历所有 `table.rows[].cells[].paragraphs`，同样识别并更新数据
- **图表不处理**：阶段 0 不处理嵌入的图表（chart），仅处理文本和表格中的数值

### 5.2 数据替换策略

```python
# 替换逻辑伪代码
for data_point in identified_data_points:
    if data_point.confidence == "low":
        skip  # 不处理低置信度数据
    
    new_value = mcp_fetch(data_point.api_source, data_point.api_endpoint)
    
    if new_value is None:
        log("API 返回空值，保留原数据")
        continue
    
    # 定位原文位置（段落或表格单元格）
    location = locate_in_docx(data_point.paragraph_index, data_point.original_text)
    
    # 替换数值，保留格式
    replace_text_preserve_format(location, data_point.original_text, 
                                 format_value(new_value, data_point.data_type))
    
    # 记录变更
    changelog.append({
        "field": data_point.data_type,
        "old": data_point.original_text,
        "new": format_value(new_value, data_point.data_type),
        "source": data_point.api_source,
        "timestamp": now()
    })
```

### 5.3 数值格式化规则

| 数据类型 | 格式规则 | 示例 |
|---------|---------|------|
| 金额（大） | 保留原文单位（$X.XB / X亿美元） | $4.2B、42亿美元 |
| 金额（小） | 千分位分隔 | $1,234,567 |
| 百分比 | 保留原文精度 | 12.3%、+5.6% |
| 数量 | 保留原文单位（K/万/亿） | 12.3万、123K |
| 日期 | 更新为数据拉取时间 | 截至2026年4月3日 |

---

## 6. 用户交互设计

### 6.1 CLI 命令

```bash
# 基础用法：刷新一份 docx 报告
autoreport refresh --input report.docx

# 指定输出路径
autoreport refresh --input report.docx --output report_updated.docx

# 预览模式：仅识别数据点，不执行更新
autoreport refresh --input report.docx --preview

# 指定要刷新的数据类型
autoreport refresh --input report.docx --types "tvl,price,fdv"

# 跳过用户确认，全部自动更新
autoreport refresh --input report.docx --auto-approve
```

### 6.2 交互流程

```
$ autoreport refresh --input uniswap_analysis.docx

[1/5] 解析文档... 完成（42 段落, 8 表格）
[2/5] 识别可更新数据点...

  发现 18 个可更新数据点：
  ┌─────┬──────────────────────┬────────────┬──────────┬───────────┐
  │  #  │ 原始数据             │ 数据类型   │ API 来源  │ 置信度    │
  ├─────┼──────────────────────┼────────────┼──────────┼───────────┤
  │  1  │ TVL $4.2B            │ tvl        │ DeFiLlama│ high      │
  │  2  │ 价格 $7.2            │ price      │ CoinGecko│ high      │
  │  3  │ FDV $7.2B            │ fdv        │ CoinGecko│ high      │
  │  4  │ 日活地址 12.3万      │ dau        │ Dune     │ medium    │
  │ ... │ ...                  │ ...        │ ...      │ ...       │
  └─────┴──────────────────────┴────────────┴──────────┴───────────┘

  [high] 14 个将自动更新
  [medium] 3 个需要确认
  [low] 1 个将跳过

  确认开始更新？(Y/n) Y

[3/5] 拉取实时数据...
  ✓ DeFiLlama: TVL, Fees, Revenue (3 项)
  ✓ CoinGecko: Price, FDV, Market Cap (5 项)
  ✓ Dune Analytics: DAU, Volume (2 项, 使用缓存)
  ✓ Snapshot: Proposals (1 项)
  ✓ GitHub: Commits, Contributors (2 项)

[4/5] 更新文档...
  更新 17/18 个数据点（1 个 API 返回空值已跳过）
  ⚠ 3 个数据变化显著（>20%）：
    - TVL: $4.2B → $3.1B (-26.2%)
    - 日活地址: 12.3万 → 8.7万 (-29.3%)
    - 30日手续费收入: $45M → $31M (-31.1%)

[5/5] 生成输出文件...
  ✓ uniswap_analysis_updated_20260403.docx

  数据更新日志已附加到文档末尾。
```

---

## 7. 输出规范

### 7.1 更新后的 docx

- 保留原始文档的全部格式（字体、颜色、加粗、表格样式、页眉页脚等）
- 仅替换被识别的数据点对应的数值文本
- 若数据显著变化（>20%），在对应数据旁以批注（comment）形式标注变化幅度

### 7.2 数据更新日志（附加章节）

在文档末尾自动追加一个「数据更新日志」章节：

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
数据更新日志
更新时间：2026-04-03 14:30:00 UTC
工具版本：CrisisInvest AutoReport v0.1
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

更新明细：
| 数据项       | 原始值   | 更新值   | 变化    | 数据来源    | 数据时间戳          |
|-------------|---------|---------|--------|------------|-------------------|
| TVL         | $4.2B   | $3.1B   | -26.2% | DeFiLlama  | 2026-04-03 14:28  |
| UNI 价格    | $7.2    | $6.8    | -5.6%  | CoinGecko  | 2026-04-03 14:29  |
| ...         | ...     | ...     | ...    | ...        | ...               |

未更新项：
- "用户增长率 340%"：数据类型无法匹配到已接入 API（置信度 low）
- "合作伙伴数量 45 家"：非 API 可获取数据，保留原值
```

---

## 8. 技术依赖

| 依赖 | 版本 | 用途 |
|------|------|------|
| Python | ≥ 3.10 | 运行环境 |
| python-docx | ≥ 0.8.11 | docx 解析与回写 |
| anthropic SDK | latest | LLM 调用（数据点识别） |
| httpx | ≥ 0.24 | API 请求（MCP Server 底层） |
| mcp SDK | latest | MCP Server 客户端 |
| pydantic | ≥ 2.0 | 数据模型校验 |

---

## 9. 阶段 0 交付范围

### ✅ In Scope

- [x] docx 文件解析模块（段落 + 表格文本提取，保留位置索引）
- [x] LLM 数据点识别引擎（输出结构化 JSON，含置信度分级）
- [x] 5 个平台的 MCP Server 集成（DeFiLlama / CoinGecko / Dune / Snapshot / GitHub）
- [x] 缓存层（与阶段 1 共用设计）
- [x] 项目名 → 各平台 ID/Slug 映射机制（与阶段 1 共用）
- [x] 数据比对与格式化替换引擎
- [x] docx 格式保持回写模块
- [x] 数据更新日志生成
- [x] CLI 基础命令（refresh --input / --preview / --auto-approve）
- [x] 显著变化提醒（>20% 变化标记）

### ❌ Out of Scope

- 新内容生成（不做分析、不写叙述段落）
- 图表更新（仅处理文本和表格中的数值）
- 多文档批量处理
- LaTeX / PDF 输出（阶段 0 仅 docx → docx）
- 15 维度分析框架
- 估值方法计算
- Web UI

---

## 10. 从阶段 0 到阶段 1 的复用路径

阶段 0 的以下模块可直接复用到阶段 1：

| 模块 | 阶段 0 实现 | 阶段 1 复用方式 |
|------|------------|----------------|
| MCP Server 集成层 | 5 个平台的 MCP 工具封装 | Phase A Step 1a 直接调用 |
| 缓存层 | 按平台/数据类型分层缓存 | 完全复用 |
| ID 映射机制 | 项目名→slug/id 模糊匹配 | 完全复用 |
| CoinGecko 限速队列 | 30次/分钟请求队列 + 退避 | 完全复用 |
| Dune 预算控制 | 每次操作 ≤5 次 API 调用 | 调整为 ≤10 次/分析 |

---

## 11. 成功衡量标准

| 指标 | 目标值 |
|------|-------|
| 文档解析成功率 | 100%（标准 docx 文件） |
| 数据点识别准确率（high 置信度） | ≥ 90% |
| 数据拉取成功率 | ≥ 85%（允许个别 API 失败） |
| 格式保持完整度 | 更新后文档格式与原文无视觉差异 |
| 单文档刷新时长 | < 3 分钟 |
| 端到端成功率 | ≥ 95% |

---

*文档结束 — Phase 0 开发已完成，2026-04-05*
