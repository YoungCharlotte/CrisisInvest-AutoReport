"""数据更新日志生成 — 在 docx 末尾附加变更摘要"""
from __future__ import annotations

import os
import shutil
import tempfile
from datetime import datetime
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from src.phase0.models import ChangeRecord, SkippedRecord


def append_changelog(
    doc_path: str,
    changes: list[ChangeRecord],
    skipped: list[SkippedRecord],
    refresh_time: datetime | None = None,
):
    """在文档末尾追加「数据更新日志」章节（原子写入，防止文件损坏）"""
    if refresh_time is None:
        refresh_time = datetime.utcnow()

    doc = Document(doc_path)

    # 分隔线
    sep = doc.add_paragraph()
    sep.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = sep.add_run("━" * 40)
    run.font.color.rgb = RGBColor(128, 128, 128)
    run.font.size = Pt(10)

    # 标题
    heading = doc.add_heading("数据更新日志", level=1)

    # 基本信息
    info = doc.add_paragraph()
    info_run = info.add_run(
        f"更新时间：{refresh_time.strftime('%Y-%m-%d %H:%M:%S UTC')}\n"
        f"工具版本：CrisisInvest AutoReport v0.1\n"
        f"更新数据点：{len(changes)} 项 | 跳过：{len(skipped)} 项"
    )
    info_run.font.size = Pt(9)
    info_run.font.color.rgb = RGBColor(100, 100, 100)

    # 更新明细表格
    if changes:
        doc.add_heading("更新明细", level=2)
        table = doc.add_table(rows=1, cols=6)
        try:
            table.style = "Table Grid"
        except KeyError:
            pass  # 中文 Word 模板可能没有此样式，使用默认样式

        # 表头
        headers = ["数据项", "原始值", "更新值", "变化", "数据来源", "数据时间戳"]
        for i, h in enumerate(headers):
            cell = table.rows[0].cells[i]
            cell.text = h
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.bold = True
                    run.font.size = Pt(9)

        # 数据行
        for change in changes:
            row = table.add_row()
            cells = row.cells
            cells[0].text = change.data_type_label
            cells[1].text = change.old_value
            cells[2].text = change.new_value

            if change.change_pct is not None:
                sign = "+" if change.change_pct > 0 else ""
                cells[3].text = f"{sign}{change.change_pct}%"
                # 显著变化标红
                if change.is_significant:
                    for para in cells[3].paragraphs:
                        for run in para.runs:
                            run.font.color.rgb = RGBColor(220, 50, 50)
                            run.font.bold = True
            else:
                cells[3].text = "—"

            cells[4].text = change.api_source.value.title()
            cells[5].text = change.data_timestamp.strftime("%Y-%m-%d %H:%M")

            # 设置字号
            for cell in cells:
                for para in cell.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(8)

    # 未更新项
    if skipped:
        doc.add_heading("未更新项", level=2)
        for item in skipped:
            p = doc.add_paragraph()
            run = p.add_run(f"- \u201c{item.original_text}\u201d\uff1a{item.reason}")
            run.font.size = Pt(9)

    # 显著变化提醒
    significant = [c for c in changes if c.is_significant]
    if significant:
        doc.add_heading("显著变化提醒（变化幅度 >20%）", level=2)
        for c in significant:
            sign = "+" if c.change_pct > 0 else ""
            p = doc.add_paragraph()
            run = p.add_run(
                f"- {c.data_type_label}: {c.old_value} → {c.new_value} ({sign}{c.change_pct}%)"
            )
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(220, 50, 50)
            run.font.bold = True

    # 原子写入：先写临时文件，成功后再替换目标文件
    dir_name = os.path.dirname(doc_path) or "."
    fd, tmp_path = tempfile.mkstemp(suffix=".docx", dir=dir_name)
    os.close(fd)
    try:
        doc.save(tmp_path)
        shutil.move(tmp_path, doc_path)
    except Exception:
        # 清理临时文件，保留原文件不受损
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
