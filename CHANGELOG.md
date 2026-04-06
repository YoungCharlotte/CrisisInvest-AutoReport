# Changelog

本文件记录 CrisisInvest AutoReport 各版本的变更内容。

## [0.1.0] - 2026-04-05

### Phase 0: docx 数据刷新管道

Phase 0 实现了最小可用管道，验证了 MCP Server 数据通路、LLM 数据点识别、端到端 docx 刷新流程三大核心假设。

#### 新增

**核心管道（`src/phase0/`）**
- `docx_parser.py` — docx 文件解析模块，支持段落 + 表格文本提取，保留位置索引，兼容 Google Docs SDT 格式
- `identifier.py` — LLM 驱动的数据点识别引擎，输出结构化 JSON，含置信度分级（high/medium/low）
- `fetcher.py` — 统一数据拉取接口，内置请求去重缓存，支持 5 个平台并行拉取
- `updater.py` — 数据比对与格式化替换引擎，支持显著变化检测（>20% 阈值）
- `formatter.py` — 数值格式化引擎，自动检测并保持原文的货币符号、单位、精度
- `docx_writer.py` — 格式保持回写模块，XML 级别操作确保字体/颜色/加粗等格式不变
- `changelog.py` — 数据更新日志生成，自动追加变更明细表、未更新项说明、显著变化提醒
- `models.py` — Pydantic 数据模型（DataPoint, ChangeRecord, SkippedRecord, RefreshResult）

**数据源集成（`src/data_sources/`）**
- `defillama.py` — DeFiLlama API 客户端，支持 TVL/手续费/收入查询，含智能 slug 变体回退
- `coingecko.py` — CoinGecko API 客户端，内置 30 次/分钟滑动窗口限速
- `dune.py` — Dune Analytics API 客户端，支持查询结果获取与执行
- `snapshot.py` — Snapshot GraphQL 客户端，支持治理空间/提案/投票数据
- `github_client.py` — GitHub REST API 客户端，支持提交活跃度/贡献者/Release 数据
- `thegraph.py` — The Graph Subgraph 客户端，含查询预算管理（20 次/会话）

**基础设施**
- `cache/cache_manager.py` — 文件级 TTL 缓存管理器，支持按平台/数据类型分层缓存
- `config.py` — 环境变量配置，含 API Key、模型选择、缓存 TTL、目录路径
- `cli.py` — CLI 入口（Click 框架），实现 `refresh`（Phase 0）和 `analyze`（Phase 1 预留）命令
- `config/project_mappings.json` — 项目名到各平台 ID/Slug 映射表（含 Uniswap, Aave, Curve, Cardano）

**项目配置**
- `setup.py` — 包安装配置，注册 `autoreport` CLI 入口
- `requirements.txt` — Python 依赖声明
- `.env.example` — 环境变量模板

#### 技术决策

- **格式保持策略**：选择 XML 级别的文本节点操作（而非段落级替换），以确保多 run 场景下格式零损失
- **LLM 识别方案**：通过详细的 System Prompt 约束 LLM 输出语义正确性（如区分绝对值 vs 比率），避免错误替换
- **缓存去重**：DataFetcher 内置 `(api_source, data_type, api_params)` 元组缓存，单次刷新内避免重复 API 调用
- **原子写入**：changelog 回写采用临时文件 + 移动策略，防止写入中断导致文档损坏

#### 阶段 1 复用资产

以下模块设计时已考虑阶段 1 复用：
- MCP Server 集成层（5 个平台的 API 客户端封装）
- 文件级 TTL 缓存层
- 项目名 → 各平台 ID/Slug 映射机制
- CoinGecko 限速队列
- Dune 查询预算控制
