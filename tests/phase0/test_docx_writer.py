"""测试 docx 格式保持回写"""
import pytest
from docx import Document
from src.phase0.docx_writer import apply_changes, _replace_in_element
from src.phase0.models import ChangeRecord, DataType, ApiSource


class TestApplyChanges:
    def _make_change(self, old, new, formatted):
        return ChangeRecord(
            data_type=DataType.PRICE,
            data_type_label="价格",
            original_text=old,
            old_value=old,
            new_value=new,
            formatted_new_text=formatted,
            api_source=ApiSource.COINGECKO,
        )

    def test_replace_in_paragraph(self, simple_docx, tmp_path):
        output = str(tmp_path / "out.docx")
        changes = [self._make_change("$0.24", "$0.25", "$0.25")]
        applied = apply_changes(simple_docx, output, changes)
        assert applied >= 1

        doc = Document(output)
        all_text = " ".join(p.text for p in doc.paragraphs)
        assert "$0.25" in all_text

    def test_replace_in_table(self, tmp_path):
        """测试表格中的文本替换（使用仅含表格数据的文件避免段落优先匹配）"""
        path = str(tmp_path / "table_only.docx")
        doc = Document()
        doc.add_paragraph("无关文本")
        table = doc.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text = "TVL"
        table.rows[0].cells[1].text = "$1.4亿"
        table.rows[1].cells[0].text = "FDV"
        table.rows[1].cells[1].text = "$108亿"
        doc.save(path)

        output = str(tmp_path / "out.docx")
        changes = [self._make_change("$1.4亿", "$1.33亿", "$1.33亿")]
        applied = apply_changes(path, output, changes)
        assert applied >= 1

        doc = Document(output)
        table_text = ""
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    table_text += cell.text + " "
        assert "$1.33亿" in table_text

    def test_no_match_returns_zero(self, simple_docx, tmp_path):
        output = str(tmp_path / "out.docx")
        changes = [self._make_change("不存在的文本", "新值", "新值")]
        applied = apply_changes(simple_docx, output, changes)
        assert applied == 0

    def test_preserves_other_content(self, simple_docx, tmp_path):
        output = str(tmp_path / "out.docx")
        changes = [self._make_change("$0.24", "$0.25", "$0.25")]
        apply_changes(simple_docx, output, changes)

        doc = Document(output)
        all_text = " ".join(p.text for p in doc.paragraphs)
        assert "Cardano" in all_text  # 其他内容未被改动
        assert "TVL" in all_text


class TestReplaceInElement:
    def test_single_run_replacement(self):
        doc = Document()
        para = doc.add_paragraph("价格 $0.24 美元")
        result = _replace_in_element(para._element, "$0.24", "$0.25")
        assert result is True
        all_t = para._element.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")
        full = "".join(t.text or "" for t in all_t)
        assert "$0.25" in full

    def test_no_match(self):
        doc = Document()
        para = doc.add_paragraph("没有数字")
        result = _replace_in_element(para._element, "$0.24", "$0.25")
        assert result is False
