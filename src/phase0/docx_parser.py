"""Step 1: docx 文档解析 — 提取段落与表格文本，保留位置索引

支持标准 docx 和 Google Docs 导出的 SDT（Structured Document Tags）格式。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from docx import Document

# XML 命名空间
_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


@dataclass
class TextBlock:
    """一个可定位的文本块"""
    text: str
    location_type: str  # "paragraph" | "table_cell"
    paragraph_index: int | None = None
    table_index: int | None = None
    row_index: int | None = None
    cell_index: int | None = None


@dataclass
class ParsedDocument:
    """解析后的文档结构"""
    paragraphs: list[TextBlock] = field(default_factory=list)
    table_cells: list[TextBlock] = field(default_factory=list)
    full_text: str = ""
    paragraph_count: int = 0
    table_count: int = 0


def _extract_paragraph_text(paragraph) -> str:
    """从段落中提取全部文本，包括 SDT 元素内的文本

    Google Docs 导出的 docx 会将文本包裹在 w:sdt > w:sdtContent > w:r > w:t 中，
    python-docx 的 paragraph.text 无法读取这些内容。
    """
    # 先尝试标准方式
    text = paragraph.text
    if text and text.strip():
        return text.strip()

    # 回退：从 XML 中提取所有 w:t 节点（含 SDT 内部）
    all_t = paragraph._element.findall(".//w:t", _NS)
    if all_t:
        return "".join(t.text or "" for t in all_t).strip()

    return ""


def _extract_cell_text(cell) -> str:
    """从表格单元格中提取文本（含 SDT）"""
    text = cell.text
    if text and text.strip():
        return text.strip()

    all_t = cell._element.findall(".//w:t", _NS)
    if all_t:
        return "".join(t.text or "" for t in all_t).strip()

    return ""


def parse_docx(file_path: str) -> ParsedDocument:
    """解析 docx 文件，提取所有段落和表格文本"""
    doc = Document(file_path)
    result = ParsedDocument()

    # 解析段落（支持 SDT）
    for i, para in enumerate(doc.paragraphs):
        text = _extract_paragraph_text(para)
        if text:
            block = TextBlock(
                text=text,
                location_type="paragraph",
                paragraph_index=i,
            )
            result.paragraphs.append(block)

    # 解析表格（支持 SDT）
    for t_idx, table in enumerate(doc.tables):
        for r_idx, row in enumerate(table.rows):
            for c_idx, cell in enumerate(row.cells):
                text = _extract_cell_text(cell)
                if text:
                    block = TextBlock(
                        text=text,
                        location_type="table_cell",
                        table_index=t_idx,
                        row_index=r_idx,
                        cell_index=c_idx,
                    )
                    result.table_cells.append(block)

    # 构建全文（供 LLM 识别使用）
    all_blocks = result.paragraphs + result.table_cells
    result.full_text = "\n".join(b.text for b in all_blocks)
    result.paragraph_count = len(doc.paragraphs)
    result.table_count = len(doc.tables)

    return result
