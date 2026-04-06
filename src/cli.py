"""CLI 入口 — autoreport 命令"""
import json
import sys
import datetime
import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.panel import Panel
from rich.table import Table

console = Console()


@click.group()
def cli():
    """CrisisInvest AutoReport — Web3 投资研究自动化系统"""
    pass


@cli.command()
@click.option("--project", "-p", required=True, help="项目名称，如 Uniswap")
@click.option("--ticker", "-t", default=None,
              help="代币 Ticker，如 UNI（不填则自动从 CoinGecko 推断）")
@click.option("--dimensions", "-d", default=None,
              help="仅分析指定维度（逗号分隔），如 '12,9,10'。不指定则分析全部15维度")
@click.option("--force-fetch", is_flag=True, default=False, help="强制重新拉取数据（忽略缓存）")
@click.option("--skip-collection", is_flag=True, default=False,
              help="跳过 web_search 定性信息采集（节省时间，仅使用 API 定量数据）")
@click.option("--no-pdf", is_flag=True, default=False, help="不生成 PDF，只输出 Markdown")
def analyze(project, ticker, dimensions, force_fetch, skip_collection, no_pdf):
    """输入 Web3 项目名，自动生成多维度投资分析报告（PDF）"""
    from src.report.generator import get_or_create_mapping, save_report, save_data_snapshot

    console.print(Panel(
        f"[bold cyan]CrisisInvest AutoReport[/bold cyan]\n"
        f"项目：[bold]{project}[/bold]"
        + (f"（{ticker}）" if ticker else "") +
        f"\n开始时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        title="分析任务启动",
    ))

    dim_ids = None
    if dimensions:
        try:
            dim_ids = [int(x.strip()) for x in dimensions.split(",")]
            console.print(f"[yellow]仅分析维度：{dim_ids}[/yellow]")
        except ValueError:
            console.print("[red]维度参数格式错误，应为逗号分隔的数字，如 '12,9,10'[/red]")
            sys.exit(1)

    # ── Step 1：项目映射 ──────────────────────────────────────
    console.print("\n[bold]Step 1/5[/bold] 获取项目平台映射...")
    with console.status("搜索各平台 ID..."):
        # ticker 为空时先用项目名推断，之后从 CoinGecko 补全
        effective_ticker = ticker or project.upper()
        mapping = get_or_create_mapping(project, effective_ticker)

    # 如果 ticker 未提供，从 CoinGecko 映射结果补全
    if not ticker:
        ticker = _infer_ticker(mapping, project)
        console.print(f"  [dim]代币 Ticker 自动推断为：[bold]{ticker}[/bold][/dim]")

    _print_mapping_table(mapping)

    # ── Step 2：定量数据拉取 ──────────────────────────────────
    console.print("\n[bold]Step 2/5[/bold] 拉取定量数据（5个平台）...")
    quantitative_data = {}
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("拉取数据...", total=5)
        quantitative_data = _fetch_quantitative_data(mapping, force_fetch, progress, task)

    _print_quant_summary(quantitative_data)

    # ── Step 3：定性信息采集 ──────────────────────────────────
    qualitative_data = {}
    if skip_collection:
        console.print("\n[yellow]Step 3/5 跳过定性信息采集（--skip-collection）[/yellow]")
        qualitative_data = {
            "dimensions": {str(i): {"sources": [], "key_findings": ""} for i in range(1, 16)}
        }
    else:
        console.print("\n[bold]Step 3/5[/bold] LLM 定性信息采集（Claude web_search）...")
        from src.agents.collection_agent import collect_qualitative_info
        with console.status("[green]Claude 正在搜索网络信息...（预计 2-5 分钟）"):
            try:
                qualitative_data = collect_qualitative_info(project, ticker, dim_ids)
                sources_count = len(qualitative_data.get("data_sources_used", []))
                console.print(f"  [green]OK[/green] 采集完成，共引用 {sources_count} 个信息源")
            except Exception as e:
                console.print(f"  [yellow]!! 定性采集失败（{e}），继续使用定量数据[/yellow]")
                qualitative_data = {
                    "dimensions": {str(i): {"sources": [], "key_findings": ""} for i in range(1, 16)}
                }

    # ── Step 4：15维度分析 ────────────────────────────────────
    console.print("\n[bold]Step 4/5[/bold] 15维度 LLM 分析（claude-opus-4-6 + adaptive thinking）...")
    from src.agents.analysis_agent import analyze_project

    analysis_results = {}
    _dim_ids = dim_ids or list(range(1, 16))
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("分析维度...", total=len(_dim_ids))
        try:
            analysis_results = _analyze_with_progress(
                project, ticker, qualitative_data, quantitative_data,
                _dim_ids, progress, task,
            )
        except Exception as e:
            console.print(f"[red]分析失败: {e}[/red]")
            sys.exit(1)

    # ── Step 5：生成报告 ──────────────────────────────────────
    console.print("\n[bold]Step 5/5[/bold] 生成中文投委会备忘录...")
    from src.agents.report_agent import generate_report

    with console.status("[green]Claude 正在撰写报告...（预计 1-3 分钟）"):
        try:
            report_content = generate_report(project, ticker, analysis_results, quantitative_data)
        except Exception as e:
            console.print(f"[yellow]报告生成失败（{e}），使用备用格式[/yellow]")
            report_content = f"# {project}（{ticker}）分析报告\n\n报告生成失败：{e}\n"

    # 保存 Markdown 报告和数据快照
    report_path = save_report(project, report_content)
    snapshot_path = save_data_snapshot(project, {
        "quantitative": quantitative_data,
        "analysis": analysis_results,
        "mapping": mapping,
    })

    # ── PDF 导出 ──────────────────────────────────────────────
    pdf_path = None
    if not no_pdf:
        pdf_path = _export_pdf(report_path, report_content, project)

    # ── 完成展示 ──────────────────────────────────────────────
    rating = analysis_results.get("investment_rating", "N/A")
    lines = [
        f"[bold green]分析完成！[/bold green]",
        f"",
        f"投资评级：[bold]{rating}[/bold]",
        f"",
        f"Markdown ：[cyan]{report_path}[/cyan]",
    ]
    if pdf_path:
        lines.append(f"PDF 报告 ：[cyan]{pdf_path}[/cyan]")
    lines.append(f"数据快照 ：[cyan]{snapshot_path}[/cyan]")

    console.print(Panel("\n".join(lines), title="任务完成", border_style="green"))


def _infer_ticker(mapping: dict, project_name: str) -> str:
    """从 CoinGecko 数据或项目名推断 ticker"""
    cg_id = mapping.get("coingecko_id")
    if cg_id:
        # CoinGecko ID 通常就是代币名的小写，取最后一个 '-' 分段前的部分
        # 如 uniswap → UNI（需要真正查一次）
        try:
            from src.data_sources.coingecko import CoinGeckoClient
            cg = CoinGeckoClient()
            data = cg._get(f"/coins/{cg_id}?localization=false&tickers=false&market_data=false"
                           "&community_data=false&developer_data=false")
            if data and data.get("symbol"):
                return data["symbol"].upper()
        except Exception:
            pass
    # 兜底：取项目名首字母缩写
    words = project_name.upper().split()
    return "".join(w[0] for w in words) if len(words) > 1 else project_name.upper()[:4]


def _export_pdf(md_path: str, md_content: str, project: str) -> str | None:
    """将 Markdown 报告转成 PDF；失败时降级为 HTML"""
    from src.report.pdf_exporter import export_pdf, export_html, XHTML2PDF_AVAILABLE, MARKDOWN_AVAILABLE

    if not MARKDOWN_AVAILABLE:
        console.print("[yellow]  !! 未安装 markdown 库，跳过 PDF 导出。运行：pip install markdown xhtml2pdf[/yellow]")
        return None

    # PDF 输出路径 = Markdown 同目录，扩展名换成 .pdf
    pdf_path = md_path.replace(".md", ".pdf")

    if XHTML2PDF_AVAILABLE:
        with console.status("[green]正在生成 PDF..."):
            try:
                export_pdf(md_content, pdf_path)
                console.print(f"  [green]OK[/green] PDF 已生成")
                return pdf_path
            except Exception as e:
                console.print(f"  [yellow]!! PDF 生成失败（{e}），降级为 HTML[/yellow]")
    else:
        console.print("[yellow]  !! xhtml2pdf 未安装，输出 HTML 版本。运行：pip install xhtml2pdf[/yellow]")

    # 降级：生成 HTML
    html_path = md_path.replace(".md", ".html")
    try:
        export_html(md_content, html_path)
        console.print(f"  [green]OK[/green] HTML 已生成（可用浏览器打印为 PDF）：{html_path}")
        return html_path
    except Exception as e2:
        console.print(f"  [yellow]!! HTML 生成也失败：{e2}[/yellow]")
        return None


def _analyze_with_progress(project, ticker, qualitative_data, quantitative_data,
                            dim_ids, progress, task):
    """带进度更新的分析"""
    from src.config import ANTHROPIC_API_KEY, ANALYSIS_MODEL
    from src.analysis.dimensions import get_dimension
    from src.analysis.valuation import ValuationEngine
    import anthropic, time

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    valuation_engine = ValuationEngine()

    from src.agents import analysis_agent as _aa

    results = {
        "project_name": project,
        "ticker": ticker,
        "analysis_timestamp": datetime.datetime.now().isoformat(),
        "dimensions": {},
        "valuation": {},
        "investment_rating": None,
        "post_check_principles": {},
    }
    accumulated_context = []

    for dim_id in dim_ids:
        dim = get_dimension(dim_id)
        if not dim:
            progress.advance(task)
            continue
        progress.update(task, description=f"分析维度 {dim_id}：{dim.name}")

        if dim_id == 12:
            val_result = _aa._run_valuation_analysis(
                client, project, ticker, quantitative_data, qualitative_data,
                accumulated_context, valuation_engine,
            )
            results["dimensions"]["12"] = val_result
            results["valuation"] = val_result.get("valuation_matrix", {})
            accumulated_context.append({
                "dimension_id": 12, "name": dim.name,
                "summary": val_result.get("summary", ""),
            })
        else:
            qual_for_dim = qualitative_data.get("dimensions", {}).get(str(dim_id), {}) or {}
            quant_subset = _aa._extract_quant_for_dim(dim, quantitative_data)
            context_str = "\n".join(
                f"维度{c['dimension_id']} {c['name']}: {c['summary']}"
                for c in accumulated_context[-5:]
            )
            prompt = (
                f"请对 {project}（{ticker}）进行「{dim.name}」维度分析。\n\n"
                f"【分析问题】：\n{chr(10).join(f'{i+1}. {q}' for i, q in enumerate(dim.questions))}\n\n"
                f"【定性信息】：\n{json.dumps(qual_for_dim, ensure_ascii=False)}\n\n"
                f"【定量数据】：\n{json.dumps(quant_subset, ensure_ascii=False)}\n"
                + (f"\n【前置维度结论】：\n{context_str}" if context_str else "")
                + "\n\n请输出 JSON 格式分析结果，包含 overall_conclusion、score、"
                  "key_risks、key_positives、summary 字段。"
            )
            # 带 rate limit 重试（等待后继续）
            for attempt in range(4):
                try:
                    response = client.messages.create(
                        model=ANALYSIS_MODEL,
                        max_tokens=3000,
                        thinking={"type": "adaptive"},
                        system=_aa.ANALYSIS_SYSTEM,
                        messages=[{"role": "user", "content": prompt}],
                    )
                    text = next((b.text for b in response.content if hasattr(b, "text")), "{}")
                    dim_result = _aa._parse_json_safe(text)
                    dim_result.setdefault("dimension_id", dim_id)
                    dim_result.setdefault("dimension_name", dim.name)
                    results["dimensions"][str(dim_id)] = dim_result
                    accumulated_context.append({
                        "dimension_id": dim_id, "name": dim.name,
                        "summary": dim_result.get("summary", dim_result.get("overall_conclusion", "")),
                    })
                    break
                except anthropic.RateLimitError:
                    if attempt == 3:
                        results["dimensions"][str(dim_id)] = {
                            "dimension_id": dim_id, "dimension_name": dim.name,
                            "error": "rate_limit", "overall_conclusion": "分析失败（rate limit）", "summary": "失败",
                        }
                        break
                    wait = 20 * (2 ** attempt)  # 20s, 40s, 80s
                    progress.update(task, description=f"维度 {dim_id} rate limit，等待 {wait}s...")
                    time.sleep(wait)
                except Exception as e:
                    results["dimensions"][str(dim_id)] = {
                        "dimension_id": dim_id, "dimension_name": dim.name,
                        "error": str(e), "overall_conclusion": "分析失败", "summary": "失败",
                    }
                    break
            # 维度间间隔，避免连续调用打满 TPM 限额
            time.sleep(5)

        progress.advance(task)

    # post_check 同样加重试
    for attempt in range(4):
        try:
            results["post_check_principles"] = _aa._run_post_check(client, project, ticker, results)
            break
        except anthropic.RateLimitError:
            if attempt == 3:
                results["post_check_principles"] = {"error": "rate_limit"}
                break
            time.sleep(20 * (2 ** attempt))
    results["investment_rating"] = _aa._determine_rating(results)
    return results


@cli.command("list")
def list_reports():
    """列出所有已生成报告"""
    from src.report.generator import list_reports as _list

    reports = _list()
    if not reports:
        console.print("[yellow]暂无已生成的报告[/yellow]")
        return

    table = Table(title="已生成报告", show_header=True, header_style="bold cyan")
    table.add_column("文件名", style="cyan")
    table.add_column("大小", justify="right")
    table.add_column("修改时间")
    for r in reports:
        table.add_row(r["filename"], f"{r['size_kb']} KB", r["modified"])

    console.print(table)


@cli.command()
@click.option("--input", "-i", "input_file", required=True, type=click.Path(exists=True),
              help="输入的 .docx 报告文件路径")
@click.option("--output", "-o", "output_file", default=None,
              help="输出文件路径（默认：原文件名_updated_日期.docx）")
@click.option("--preview", is_flag=True, default=False,
              help="预览模式：仅识别数据点，不执行更新")
@click.option("--types", default=None,
              help="仅刷新指定数据类型（逗号分隔），如 'tvl,price,fdv'")
@click.option("--auto-approve", is_flag=True, default=False,
              help="跳过用户确认，全部自动更新")
def refresh(input_file, output_file, preview, types, auto_approve):
    """刷新 docx 报告中的实时数据（Phase 0 核心功能）"""
    import os
    from src.phase0.docx_parser import parse_docx
    from src.phase0.identifier import identify_data_points
    from src.phase0.fetcher import DataFetcher
    from src.phase0.updater import process_data_points, update_date_references
    from src.phase0.docx_writer import apply_changes
    from src.phase0.changelog import append_changelog
    from src.phase0.models import Confidence, DataType, RefreshResult
    from src.report.generator import load_project_mappings

    console.print(Panel(
        f"[bold cyan]CrisisInvest AutoReport — 数据刷新[/bold cyan]\n"
        f"输入文件：[bold]{input_file}[/bold]\n"
        f"时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        title="Phase 0 数据刷新",
    ))

    # ── Step 1: 文档解析 ───────────────────────────────────────
    console.print("\n[bold][1/5][/bold] 解析文档...")
    try:
        parsed = parse_docx(input_file)
        console.print(
            f"  [green]完成[/green]（{parsed.paragraph_count} 段落, {parsed.table_count} 表格）"
        )
    except Exception as e:
        console.print(f"  [red]文档解析失败: {e}[/red]")
        sys.exit(1)

    # ── Step 2: 数据点识别 ─────────────────────────────────────
    console.print("\n[bold][2/5][/bold] 识别可更新数据点...")

    # 加载已有项目映射供 LLM 参考
    project_mappings = load_project_mappings()

    with console.status("[green]LLM 正在识别数据点..."):
        data_points = identify_data_points(parsed, project_mappings)

    # 按 types 参数过滤
    if types:
        allowed = {DataType(t.strip()) for t in types.split(",") if t.strip()}
        data_points = [dp for dp in data_points if dp.data_type in allowed]

    # 按置信度分组
    high = [dp for dp in data_points if dp.confidence == Confidence.HIGH]
    medium = [dp for dp in data_points if dp.confidence == Confidence.MEDIUM]
    low = [dp for dp in data_points if dp.confidence == Confidence.LOW]

    # 展示识别结果
    console.print(f"\n  发现 [bold]{len(data_points)}[/bold] 个可更新数据点：")

    table = Table(show_header=True, header_style="bold blue")
    table.add_column("#", justify="right", width=4)
    table.add_column("原始数据", max_width=30)
    table.add_column("数据类型")
    table.add_column("项目")
    table.add_column("API 来源")
    table.add_column("置信度")

    for i, dp in enumerate(data_points, 1):
        conf_style = {"high": "green", "medium": "yellow", "low": "red"}[dp.confidence.value]
        table.add_row(
            str(i),
            dp.original_text[:30],
            dp.data_type.value,
            dp.project_name,
            dp.api_source.value.title(),
            f"[{conf_style}]{dp.confidence.value}[/{conf_style}]",
        )
    console.print(table)

    console.print(f"\n  [green][high][/green] {len(high)} 个将自动更新")
    console.print(f"  [yellow][medium][/yellow] {len(medium)} 个需要确认")
    console.print(f"  [red][low][/red] {len(low)} 个将跳过")

    if preview:
        # 预览模式：拉取实时数据并展示对比，但不写入文件
        console.print("\n[bold]预览模式 — 拉取数据对比，不写入文件[/bold]")

        fetcher = DataFetcher()
        fetcher.dune.reset_budget()
        points_to_preview = [dp for dp in data_points if dp.confidence != Confidence.LOW]

        from src.phase0.formatter import format_value, extract_number
        preview_table = Table(show_header=True, header_style="bold cyan", title="预览：数据对比")
        preview_table.add_column("#", justify="right", width=4)
        preview_table.add_column("数据项", max_width=20)
        preview_table.add_column("原始值", max_width=20)
        preview_table.add_column("最新值", max_width=20)
        preview_table.add_column("变化", max_width=10)

        for i, dp in enumerate(points_to_preview, 1):
            new_val = fetcher.fetch(dp)
            if new_val is None:
                preview_table.add_row(str(i), dp.data_type.value, dp.original_text[:20], "[red]N/A[/red]", "-")
                continue
            formatted = format_value(new_val, dp.data_type, dp.original_text)
            old_num = extract_number(dp.original_text)
            change_str = "-"
            if old_num and old_num != 0:
                pct = (new_val - old_num) / abs(old_num) * 100
                sign = "+" if pct > 0 else ""
                style = "red" if abs(pct) > 20 else "green"
                change_str = f"[{style}]{sign}{pct:.1f}%[/{style}]"
            preview_table.add_row(str(i), dp.data_type.value, dp.original_text[:20], formatted, change_str)

        console.print(preview_table)
        console.print("\n[yellow]预览结束，未修改任何文件。去掉 --preview 执行实际更新。[/yellow]")
        return

    # 确认
    if not auto_approve and medium:
        if not click.confirm("\n  确认开始更新？", default=True):
            console.print("[yellow]已取消[/yellow]")
            return

    # ── Step 3: 拉取实时数据 ───────────────────────────────────
    console.print("\n[bold][3/5][/bold] 拉取实时数据...")

    fetcher = DataFetcher()
    # 重置 Dune 预算
    fetcher.dune.reset_budget()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("拉取数据...", total=1)
        # 只处理 high + medium 置信度的数据点
        points_to_process = [dp for dp in data_points if dp.confidence != Confidence.LOW]
        changes, skipped = process_data_points(points_to_process, fetcher)
        # 低置信度直接加入 skipped
        from src.phase0.models import SkippedRecord
        for dp in low:
            skipped.append(SkippedRecord(
                original_text=dp.original_text,
                reason="置信度 low，无法匹配到已接入 API",
                data_type=dp.data_type,
            ))
        progress.advance(task)

    # 展示拉取结果
    sources_hit = set(c.api_source.value for c in changes)
    for src_name in ["defillama", "coingecko", "dune", "snapshot", "github"]:
        items = [c for c in changes if c.api_source.value == src_name]
        if items:
            console.print(f"  [green]OK[/green] {src_name.title()}: {', '.join(c.data_type_label for c in items)} ({len(items)} 项)")

    # ── Step 4: 更新文档 ───────────────────────────────────────
    console.print(f"\n[bold][4/5][/bold] 更新文档...")
    console.print(f"  更新 {len(changes)}/{len(data_points)} 个数据点（{len(skipped)} 个跳过）")

    # 显著变化提醒
    significant = [c for c in changes if c.is_significant]
    if significant:
        console.print(f"  [yellow]!! {len(significant)} 个数据变化显著（>20%）：[/yellow]")
        for c in significant:
            sign = "+" if (c.change_pct or 0) > 0 else ""
            console.print(f"    - {c.data_type_label}: {c.old_value} → {c.new_value} ({sign}{c.change_pct}%)")

    # 生成输出路径
    if not output_file:
        base = os.path.splitext(input_file)[0]
        date_str = datetime.datetime.now().strftime("%Y%m%d")
        output_file = f"{base}_updated_{date_str}.docx"

    # 更新文档中的日期引用
    from src.phase0.updater import update_date_references
    for change in changes:
        change.formatted_new_text = update_date_references(change.formatted_new_text)

    # 应用变更
    applied = apply_changes(input_file, output_file, changes)

    # ── Step 5: 生成输出文件 ───────────────────────────────────
    console.print(f"\n[bold][5/5][/bold] 生成输出文件...")

    # 追加更新日志
    append_changelog(output_file, changes, skipped)

    console.print(f"  [green]OK[/green] {output_file}")
    console.print(f"\n  数据更新日志已附加到文档末尾。")

    # 最终汇总
    result = RefreshResult(
        input_file=input_file,
        output_file=output_file,
        total_identified=len(data_points),
        total_updated=applied,
        total_skipped=len(skipped),
        changes=changes,
        skipped=skipped,
        significant_changes=significant,
    )

    console.print(Panel(
        f"[bold green]数据刷新完成[/bold green]\n\n"
        f"识别数据点：{result.total_identified}\n"
        f"成功更新：{result.total_updated}\n"
        f"跳过：{result.total_skipped}\n"
        f"显著变化：{len(result.significant_changes)}\n\n"
        f"输出文件：[cyan]{result.output_file}[/cyan]",
        title="刷新结果",
        border_style="green",
    ))


@cli.command()
@click.option("--host", default="0.0.0.0", help="监听地址（默认 0.0.0.0）")
@click.option("--port", default=5000, type=int, help="监听端口（默认 5000）")
@click.option("--debug", is_flag=True, default=False, help="开启 debug 模式")
def web(host, port, debug):
    """启动 Web 界面（上传 docx → 数据刷新 → 下载）"""
    from src.web.app import create_app

    app = create_app()
    console.print(Panel(
        f"[bold cyan]CrisisInvest AutoReport — Web Server[/bold cyan]\n"
        f"地址：[bold]http://{host}:{port}[/bold]\n"
        f"Debug：{'开启' if debug else '关闭'}",
        title="Phase 0 Web 界面",
    ))
    app.run(host=host, port=port, debug=debug)


@cli.command()
@click.option("--projects", "-p", required=True, help="逗号分隔的项目名，如 'Uniswap,Curve'")
def compare(projects):
    """对比两个已分析项目的估值（需已有报告）"""
    from src.report.generator import list_reports as _list

    project_list = [p.strip() for p in projects.split(",")]
    reports = _list()
    console.print(f"[yellow]对比功能正在开发中，已有报告：{len(reports)} 个[/yellow]")
    for r in reports:
        console.print(f"  - {r['filename']}")


# ── 辅助函数 ──────────────────────────────────────────────────

def _fetch_quantitative_data(mapping: dict, force_fetch: bool, progress, task) -> dict:
    """顺序拉取5个平台的定量数据"""
    from src.data_sources.defillama import DefiLlamaClient
    from src.data_sources.coingecko import CoinGeckoClient
    from src.data_sources.thegraph import TheGraphClient
    from src.data_sources.snapshot import SnapshotClient
    from src.data_sources.github_client import GitHubClient

    data = {}

    # DeFiLlama
    progress.update(task, description="[DeFiLlama] 拉取 TVL + 手续费...")
    try:
        dl = DefiLlamaClient()
        slug = mapping.get("defillama_slug")
        is_chain = mapping.get("defillama_type") == "chain"
        if slug:
            if is_chain:
                # L1/L2 链：使用链级 TVL 端点
                data["tvl"] = dl.get_chain_tvl(slug)
                data["tvl_history"] = dl.get_chain_tvl_history_90d(slug)
                data["annual_fees"] = dl.get_annual_fees(slug)
                data["annual_revenue"] = dl.get_annual_revenue(slug)
            else:
                data["tvl"] = dl.get_current_tvl(slug)
                data["annual_fees"] = dl.get_annual_fees(slug)
                data["annual_revenue"] = dl.get_annual_revenue(slug)
                data["tvl_history"] = dl.get_tvl_history_90d(slug)
                # TVL 为 None 时降级为链级查询
                if data["tvl"] is None:
                    data["tvl"] = dl.get_chain_tvl(slug)
                    data["tvl_history"] = dl.get_chain_tvl_history_90d(slug)
            fees_raw = dl.get_protocol_fees(slug)
            if fees_raw:
                daily = fees_raw.get("totalDataChart") or []
                data["revenue_history"] = [entry[1] for entry in daily[-365:] if len(entry) > 1]
    except Exception as e:
        console.print(f"  [yellow]!! DeFiLlama 失败: {e}[/yellow]")
    progress.advance(task)

    # CoinGecko
    progress.update(task, description="[CoinGecko] 拉取 FDV + 价格历史...")
    try:
        cg = CoinGeckoClient()
        cg_id = mapping.get("coingecko_id")
        if cg_id:
            data["fdv"] = cg.get_fdv(cg_id)
            data["market_cap"] = cg.get_market_cap(cg_id)
            data["current_price"] = cg.get_current_price(cg_id)
            data["circulating_supply"] = cg.get_circulating_supply(cg_id)
            data["total_supply"] = cg.get_total_supply(cg_id)
            chart = cg.get_market_chart(cg_id, days=90)
            if chart:
                data["price_history"] = chart.get("prices", [])
    except Exception as e:
        console.print(f"  [yellow]!! CoinGecko 失败: {e}[/yellow]")
    progress.advance(task)

    # The Graph
    progress.update(task, description="[TheGraph] 拉取链上数据...")
    try:
        tg = TheGraphClient()
        subgraph_id = mapping.get("the_graph_subgraph_id")
        if subgraph_id:
            metrics = tg.get_protocol_metrics(subgraph_id)
            if metrics and metrics.get("protocols"):
                p = metrics["protocols"][0]
                data["cumulative_unique_users"] = p.get("cumulativeUniqueUsers")
                data["cumulative_volume_usd"] = p.get("cumulativeVolumeUSD")
            daily_users = tg.get_daily_active_users(subgraph_id, days=30)
            if daily_users:
                data["active_addresses_history"] = [
                    u.get("dailyActiveUsers", 0) for u in daily_users if u.get("dailyActiveUsers")
                ]
            daily_vol = tg.get_daily_volume(subgraph_id, days=7)
            if daily_vol:
                vols = [float(v.get("dailyVolumeUSD", 0)) for v in daily_vol if v.get("dailyVolumeUSD")]
                if vols:
                    data["daily_volume_usd"] = sum(vols) / len(vols)
    except Exception as e:
        console.print(f"  [yellow]!! TheGraph 失败: {e}[/yellow]")
    progress.advance(task)

    # Snapshot
    progress.update(task, description="[Snapshot] 拉取治理数据...")
    try:
        snap = SnapshotClient()
        space_id = mapping.get("snapshot_space")
        if space_id:
            gov_summary = snap.get_governance_summary(space_id)
            data["governance"] = gov_summary
    except Exception as e:
        console.print(f"  [yellow]!! Snapshot 失败: {e}[/yellow]")
    progress.advance(task)

    # GitHub
    progress.update(task, description="[GitHub] 拉取开发活跃度...")
    try:
        gh = GitHubClient()
        org = mapping.get("github_org")
        repos = mapping.get("github_repos", [])
        if org and repos:
            dev_summary = gh.get_dev_summary(org, repos)
            data["commits_last_4_weeks"] = dev_summary.get("commits_last_4_weeks")
            data["active_contributors"] = dev_summary.get("active_contributors_count")
            data["recent_releases"] = dev_summary.get("recent_releases", [])
            activity = gh.get_commit_activity(org, repos[0]) if repos else None
            if activity:
                data["total_commits"] = sum(w.get("total", 0) for w in activity)
    except Exception as e:
        console.print(f"  [yellow]!! GitHub 失败: {e}[/yellow]")
    progress.advance(task)

    return data


def _print_mapping_table(mapping: dict):
    table = Table(title="项目平台映射", show_header=True, header_style="bold blue")
    table.add_column("平台")
    table.add_column("ID / Slug")
    table.add_row("DeFiLlama", mapping.get("defillama_slug") or "[red]未找到[/red]")
    table.add_row("CoinGecko",  mapping.get("coingecko_id")    or "[red]未找到[/red]")
    table.add_row("GitHub",
                  f"{mapping.get('github_org')}/{', '.join(mapping.get('github_repos', []))}"
                  if mapping.get("github_org") else "[red]未找到[/red]")
    table.add_row("Snapshot",   mapping.get("snapshot_space")  or "[yellow]未找到[/yellow]")
    table.add_row("The Graph",  mapping.get("the_graph_subgraph_id") or "[yellow]未配置[/yellow]")
    console.print(table)


def _print_quant_summary(data: dict):
    table = Table(title="定量数据摘要", show_header=True, header_style="bold green")
    table.add_column("指标")
    table.add_column("数值", justify="right")

    def fmt(v):
        if v is None:
            return "[red]N/A[/red]"
        if isinstance(v, (int, float)) and v > 1_000_000:
            return f"${v / 1_000_000:.1f}M"
        if isinstance(v, float):
            return f"${v:,.2f}"
        return str(v)

    table.add_row("FDV",        fmt(data.get("fdv")))
    table.add_row("市值",       fmt(data.get("market_cap")))
    table.add_row("当前价格",   fmt(data.get("current_price")))
    table.add_row("TVL",        fmt(data.get("tvl")))
    table.add_row("年化收入",   fmt(data.get("annual_revenue")))
    table.add_row("年化手续费", fmt(data.get("annual_fees")))
    table.add_row("活跃贡献者", str(data.get("active_contributors") or "N/A"))
    table.add_row("近4周提交",  str(data.get("commits_last_4_weeks") or "N/A"))
    console.print(table)


if __name__ == "__main__":
    cli()