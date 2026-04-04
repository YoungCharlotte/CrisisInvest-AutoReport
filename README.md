# CrisisInvest AutoReport

Web3 投研报告自动化工具 — 自动识别 `.docx` 报告中的定量数据点，通过多平台 API 拉取实时数据并刷新文档。

## Phase 0 功能概览

将用户上传的 Web3 行业研究报告（`.docx`）中的过期数据自动替换为最新实时数据，保留原始文档格式。

**核心流程：**

```
docx 上传 → 文档解析 → LLM 数据点识别 → 多平台 API 拉取 → 格式保持回写 → 输出更新后 docx
```

**已接入数据源：**

| 平台 | 数据类型 |
|------|---------|
| DeFiLlama | TVL、手续费、协议收入 |
| CoinGecko | 价格、FDV、市值、流通量 |
| Dune Analytics | 链上活跃数据、交易量 |
| Snapshot | 治理提案、投票数据 |
| GitHub | 开发活跃度、贡献者数据 |

## 快速开始

### 环境要求

- Python >= 3.10

### 安装

```bash
# 克隆仓库
git clone https://github.com/YoungCharlotte/CrisisInvest-AutoReport.git
cd CrisisInvest-AutoReport

# 安装依赖
pip install -r requirements.txt

# 或以开发模式安装
pip install -e .
```

### 配置

复制环境变量模板并填入 API Key：

```bash
cp .env.example .env
```

需要配置的 Key：

| 变量名 | 必需 | 说明 |
|--------|------|------|
| `ANTHROPIC_API_KEY` | 是 | Claude API Key，用于 LLM 数据点识别 |
| `GITHUB_TOKEN` | 否 | GitHub Personal Access Token |
| `COINGECKO_API_KEY` | 否 | CoinGecko API Key（免费 Demo 即可） |
| `DUNE_API_KEY` | 否 | Dune Analytics API Key |
| `THE_GRAPH_API_KEY` | 否 | The Graph Gateway Key |

### 使用

```bash
# 刷新一份 docx 报告
autoreport refresh --input report.docx

# 指定输出路径
autoreport refresh --input report.docx --output report_updated.docx

# 仅预览识别到的数据点，不执行更新
autoreport refresh --input report.docx --preview

# 指定要刷新的数据类型
autoreport refresh --input report.docx --types "tvl,price,fdv"

# 跳过确认，全部自动更新
autoreport refresh --input report.docx --auto-approve
```

**输出示例：**

```
$ autoreport refresh --input uniswap_analysis.docx

[1/5] 解析文档... 完成（42 段落, 8 表格）
[2/5] 识别可更新数据点... 发现 18 个
[3/5] 拉取实时数据...
  ✓ DeFiLlama: TVL, Fees, Revenue (3 项)
  ✓ CoinGecko: Price, FDV, Market Cap (5 项)
  ✓ Dune Analytics: DAU, Volume (2 项)
  ✓ Snapshot: Proposals (1 项)
  ✓ GitHub: Commits, Contributors (2 项)
[4/5] 更新文档... 17/18 个数据点已更新
[5/5] 生成输出文件...
  ✓ uniswap_analysis_updated_20260403.docx
```

## 项目结构

```
CrisisInvest-AutoReport/
├── src/
│   ├── cli.py                  # CLI 入口（Click 框架）
│   ├── config.py               # 环境变量与全局配置
│   ├── phase0/                 # Phase 0 核心模块
│   │   ├── models.py           #   数据模型（DataPoint, ChangeRecord 等）
│   │   ├── docx_parser.py      #   Step 1: docx 解析
│   │   ├── identifier.py       #   Step 2: LLM 数据点识别
│   │   ├── fetcher.py          #   Step 3: 多平台数据拉取
│   │   ├── updater.py          #   Step 4: 数据比对与更新
│   │   ├── formatter.py        #   数值格式化引擎
│   │   ├── docx_writer.py      #   Step 5: 格式保持回写
│   │   └── changelog.py        #   更新日志生成
│   ├── data_sources/           # API 客户端
│   │   ├── defillama.py        #   DeFiLlama API
│   │   ├── coingecko.py        #   CoinGecko API（30次/分钟限速）
│   │   ├── dune.py             #   Dune Analytics API
│   │   ├── snapshot.py         #   Snapshot GraphQL API
│   │   ├── github_client.py    #   GitHub REST API
│   │   └── thegraph.py         #   The Graph Subgraph API
│   ├── cache/
│   │   └── cache_manager.py    #   文件级 TTL 缓存
│   ├── agents/                 #   Phase 1 Agent 预留
│   ├── analysis/               #   Phase 1 分析引擎预留
│   └── report/                 #   Phase 1 报告生成预留
├── config/
│   └── project_mappings.json   # 项目名 → 各平台 ID 映射
├── data/
│   ├── cache/                  # API 响应缓存
│   └── snapshots/              # 数据快照
├── docs/
│   ├── PRD-Phase0.md           # Phase 0 产品需求文档
│   └── PRD-Phase1.md           # Phase 1 产品需求文档
├── reports/                    # 生成的报告输出
├── .env.example                # 环境变量模板
├── requirements.txt            # Python 依赖
└── setup.py                    # 包安装配置
```

## 数据点识别规则

系统通过 LLM 识别文档中的定量数据，按置信度分级处理：

| 置信度 | 处理方式 |
|--------|---------|
| **high** | 自动更新 |
| **medium** | 更新但标记供用户确认 |
| **low** | 不更新，保留原值并记录 |

支持的数据类型：TVL、协议收入/手续费、代币价格、FDV/市值、流通量/总供给量、日活地址、链上交易量、治理提案数据、GitHub 活跃度、代币解锁等。

## 缓存策略

| 数据源 | 缓存 TTL |
|--------|---------|
| CoinGecko 价格 | 5 分钟 |
| DeFiLlama TVL/Fee | 1 小时 |
| Dune Analytics | 24 小时 |
| Snapshot | 6 小时 |
| GitHub | 24 小时 |

## License

MIT
