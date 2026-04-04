"""测试 docx 文档解析"""
import pytest
from docx import Document
from src.phase0.docx_parser import parse_docx, _extract_paragraph_text


class TestParseDocx:
    def test_basic_paragraphs(self, simple_docx):
        parsed = parse_docx(simple_docx)
        assert parsed.paragraph_count > 0
        assert len(parsed.paragraphs) >= 4
        texts = [b.text for b in parsed.paragraphs]
        assert any("Cardano" in t for t in texts)
        assert any("$0.24" in t for t in texts)

    def test_table_cells(self, simple_docx):
        parsed = parse_docx(simple_docx)
        assert parsed.table_count == 1
        assert len(parsed.table_cells) >= 4
        cell_texts = [b.text for b in parsed.table_cells]
        assert "$0.24" in cell_texts
        assert "$1.4亿" in cell_texts

    def test_full_text_combined(self, simple_docx):
        parsed = parse_docx(simple_docx)
        assert len(parsed.full_text) > 0
        assert "$0.24" in parsed.full_text
        assert "TVL" in parsed.full_text

    def test_location_indices(self, simple_docx):
        parsed = parse_docx(simple_docx)
        for block in parsed.paragraphs:
            assert block.location_type == "paragraph"
            assert block.paragraph_index is not None
        for block in parsed.table_cells:
            assert block.location_type == "table_cell"
            assert block.table_index is not None
            assert block.row_index is not None
            assert block.cell_index is not None

    def test_empty_docx(self, tmp_path):
        path = str(tmp_path / "empty.docx")
        doc = Document()
        doc.add_paragraph("")
        doc.save(path)
        parsed = parse_docx(path)
        assert len(parsed.paragraphs) == 0
        assert len(parsed.table_cells) == 0

    def test_chinese_content(self, tmp_path):
        path = str(tmp_path / "chinese.docx")
        doc = Document()
        doc.add_paragraph("市值约$87亿，FDV约$108亿")
        doc.add_paragraph("截至2026年3月30日")
        doc.save(path)
        parsed = parse_docx(path)
        assert len(parsed.paragraphs) == 2
        assert "$87亿" in parsed.paragraphs[0].text
