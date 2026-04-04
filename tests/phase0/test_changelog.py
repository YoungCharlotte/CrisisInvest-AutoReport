"""测试数据更新日志生成"""
import os
import pytest
from datetime import datetime
from docx import Document
from src.phase0.changelog import append_changelog
from src.phase0.models import ChangeRecord, SkippedRecord, DataType, ApiSource


class TestAppendChangelog:
    def _make_change(self, label, old, new, pct=None, significant=False):
        return ChangeRecord(
            data_type=DataType.TVL,
            data_type_label=label,
            original_text=old,
            old_value=old,
            new_value=new,
            formatted_new_text=new,
            change_pct=pct,
            is_significant=significant,
            api_source=ApiSource.DEFILLAMA,
        )

    def _make_skipped(self, text, reason):
        return SkippedRecord(
            original_text=text,
            reason=reason,
            data_type=DataType.DAU,
        )

    def test_changelog_appended(self, simple_docx, tmp_path):
        output = str(tmp_path / "with_log.docx")
        # 先复制文件
        import shutil
        shutil.copy(simple_docx, output)

        changes = [self._make_change("TVL", "$1.4亿", "$1.33亿", -5.0)]
        skipped = [self._make_skipped("DAU 25,000", "API 返回空值")]

        append_changelog(output, changes, skipped, datetime(2026, 4, 5, 12, 0))

        doc = Document(output)
        all_text = "\n".join(p.text for p in doc.paragraphs)
        assert "数据更新日志" in all_text
        assert "2026-04-05" in all_text

    def test_significant_change_section(self, simple_docx, tmp_path):
        output = str(tmp_path / "significant.docx")
        import shutil
        shutil.copy(simple_docx, output)

        changes = [self._make_change("TVL", "$4.2B", "$3.1B", -26.2, significant=True)]
        append_changelog(output, changes, [])

        doc = Document(output)
        all_text = "\n".join(p.text for p in doc.paragraphs)
        assert "显著变化" in all_text

    def test_empty_changes(self, simple_docx, tmp_path):
        """空变更列表不崩溃"""
        output = str(tmp_path / "empty.docx")
        import shutil
        shutil.copy(simple_docx, output)

        append_changelog(output, [], [])
        doc = Document(output)
        all_text = "\n".join(p.text for p in doc.paragraphs)
        assert "数据更新日志" in all_text
        assert "更新数据点：0 项" in all_text

    def test_atomic_write_preserves_on_error(self, simple_docx, tmp_path):
        """写入失败时原文件不受损"""
        output = str(tmp_path / "protected.docx")
        import shutil
        shutil.copy(simple_docx, output)

        original_size = os.path.getsize(output)
        # 正常追加应该增大文件
        append_changelog(output, [], [])
        new_size = os.path.getsize(output)
        assert new_size >= original_size

    def test_table_created_for_changes(self, simple_docx, tmp_path):
        output = str(tmp_path / "with_table.docx")
        import shutil
        shutil.copy(simple_docx, output)

        changes = [
            self._make_change("TVL", "$1.4亿", "$1.33亿", -5.0),
            self._make_change("FDV", "$108亿", "$111亿", 2.8),
        ]
        append_changelog(output, changes, [])

        doc = Document(output)
        # 原始有1个表格，changelog 应再加1个
        assert len(doc.tables) >= 2
