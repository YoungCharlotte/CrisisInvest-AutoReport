"""Step 5: docx 格式保持回写 — 替换数据但不改变格式

支持标准 docx 和 Google Docs 导出的 SDT（Structured Document Tags）格式。
"""
from __future__ import annotations

from docx import Document
from src.phase0.models import ChangeRecord

_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def apply_changes(
    input_path: str,
    output_path: str,
    changes: list[ChangeRecord],
) -> int:
    """将变更应用到 docx 文件，保持原始格式

    Returns:
        实际替换成功的数据点数量
    """
    doc = Document(input_path)
    applied = 0

    for change in changes:
        old_text = change.original_text
        new_text = change.formatted_new_text

        # 在段落中查找并替换
        found = False
        for para in doc.paragraphs:
            if _replace_in_element(para._element, old_text, new_text):
                applied += 1
                found = True
                break

        if found:
            continue

        # 在表格中查找并替换
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if _replace_in_element(cell._element, old_text, new_text):
                        applied += 1
                        found = True
                        break
                if found:
                    break
            if found:
                break

    doc.save(output_path)
    return applied


def _replace_in_element(element, old_text: str, new_text: str) -> bool:
    """在 XML 元素中查找并替换文本（支持 SDT）

    策略：
    1. 收集元素内所有 w:t 节点（含 SDT 内部）
    2. 拼接全文，定位 old_text
    3. 按 w:t 节点边界分配新文本，保留每个节点的格式
    """
    t_nodes = element.findall(".//w:t", _NS)
    if not t_nodes:
        return False

    # 拼接全文
    full_text = "".join(t.text or "" for t in t_nodes)
    if old_text not in full_text:
        return False

    # 构建字符到 t_node 的映射
    char_map = []  # [(t_node_index, char_offset_in_node)]
    for t_idx, t_node in enumerate(t_nodes):
        node_text = t_node.text or ""
        for c_idx in range(len(node_text)):
            char_map.append((t_idx, c_idx))

    # 定位替换范围
    start = full_text.find(old_text)
    if start == -1 or start >= len(char_map):
        return False
    end = start + len(old_text)
    if end > len(char_map):
        return False

    start_t_idx, start_char = char_map[start]
    end_t_idx, end_char = char_map[end - 1]

    # 同一个 t_node 内的替换
    if start_t_idx == end_t_idx:
        t = t_nodes[start_t_idx]
        t.text = t.text[:start_char] + new_text + t.text[end_char + 1:]
        return True

    # 跨多个 t_node：第一个节点放新文本，中间清空，最后截断
    t_nodes[start_t_idx].text = (t_nodes[start_t_idx].text or "")[:start_char] + new_text

    for t_idx in range(start_t_idx + 1, end_t_idx):
        t_nodes[t_idx].text = ""

    t_nodes[end_t_idx].text = (t_nodes[end_t_idx].text or "")[end_char + 1:]

    return True
