#!/usr/bin/env python3
"""将 实验报告.md 转换为格式化的 .docx 文件"""

import re
import sys
from docx import Document
from docx.shared import Pt, Inches, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


def set_cell_shading(cell, color):
    """设置表格单元格底色"""
    shading = OxmlElement('w:shd')
    shading.set(qn('w:fill'), color)
    shading.set(qn('w:val'), 'clear')
    cell._tc.get_or_add_tcPr().append(shading)


def add_table_from_md(doc, lines, start_idx):
    """解析 markdown 表格并添加到 docx，返回 (table, end_idx)"""
    i = start_idx
    # 读取表头行
    header_line = lines[i].strip()
    headers = [h.strip() for h in header_line.strip('|').split('|')]
    i += 1
    # 跳过分隔行 (|---|---|)
    i += 1

    # 读取数据行
    data_rows = []
    while i < len(lines) and lines[i].strip().startswith('|'):
        row = [c.strip() for c in lines[i].strip().strip('|').split('|')]
        data_rows.append(row)
        i += 1

    # 找到最大列数
    max_cols = max(len(headers), max((len(r) for r in data_rows), default=0))

    table = doc.add_table(rows=1 + len(data_rows), cols=max_cols)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # 表头
    for c, h in enumerate(headers):
        cell = table.rows[0].cells[c]
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(h)
        run.bold = True
        run.font.size = Pt(9)
        set_cell_shading(cell, 'D9E2F3')

    # 数据行
    for r, row in enumerate(data_rows):
        for c, val in enumerate(row):
            if c < max_cols:
                cell = table.rows[r + 1].cells[c]
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = p.add_run(val)
                run.font.size = Pt(9)

    return table, i - 1


def parse_inline_formatting(paragraph, text):
    """解析行内格式（粗体、斜体等）并应用到段落"""
    # 处理 **粗体**
    parts = re.split(r'(\*\*.*?\*\*)', text)
    for part in parts:
        if part.startswith('**') and part.endswith('**'):
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        elif part.startswith('*') and part.endswith('*') and not part.startswith('**'):
            run = paragraph.add_run(part[1:-1])
            run.italic = True
        else:
            # 处理行内代码 `code`
            sub_parts = re.split(r'(`[^`]+`)', part)
            for sp in sub_parts:
                if sp.startswith('`') and sp.endswith('`'):
                    run = paragraph.add_run(sp[1:-1])
                    run.font.name = 'Courier New'
                    run.font.size = Pt(9)
                else:
                    paragraph.add_run(sp)


def is_inside_code_block(lines, idx):
    """检查当前行是否在代码块内"""
    count = 0
    for j in range(idx + 1):
        if lines[j].strip().startswith('```'):
            count += 1
    return count % 2 == 1


def is_inside_table(lines, idx):
    """检查当前行是否在表格内"""
    # 向前找最近的 ```，向后找最近的 ```
    # 简单判断：当前行以 | 开头且在最近的空行之前有分隔行
    if not lines[idx].strip().startswith('|'):
        return False
    # 向前看是否在表格区块中
    for j in range(idx, -1, -1):
        l = lines[j].strip()
        if not l:
            return False
        if not l.startswith('|'):
            return False
        if re.match(r'^\|[-:\s|]+\|$', l):
            return True
    return False


def should_skip_in_table(lines, idx):
    """表格内部的分隔行应跳过"""
    l = lines[idx].strip()
    return bool(re.match(r'^\|[-:\s|]+\|$', l))


def convert_md_to_docx(md_path, docx_path):
    """主转换函数"""
    with open(md_path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.split('\n')

    doc = Document()

    # 设置默认字体
    style = doc.styles['Normal']
    font = style.font
    font.name = '宋体'
    font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

    # 设置页边距
    for section in doc.sections:
        section.top_margin = Cm(2.54)
        section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(3.18)
        section.right_margin = Cm(3.18)

    i = 0
    code_block_lines = []
    in_code_block = False
    processed_tables = set()  # 记录已处理的表格起始行

    while i < len(lines):
        line = lines[i]

        # 处理代码块
        if line.strip().startswith('```'):
            if in_code_block:
                # 结束代码块
                code_text = '\n'.join(code_block_lines)
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Cm(1)
                p.paragraph_format.space_before = Pt(4)
                p.paragraph_format.space_after = Pt(4)
                run = p.add_run(code_text)
                run.font.name = 'Courier New'
                run.font.size = Pt(8)
                # 浅灰背景通过段落底纹
                pPr = p._p.get_or_add_pPr()
                shd = OxmlElement('w:shd')
                shd.set(qn('w:fill'), 'F2F2F2')
                shd.set(qn('w:val'), 'clear')
                pPr.append(shd)
                code_block_lines = []
                in_code_block = False
            else:
                in_code_block = True
            i += 1
            continue

        if in_code_block:
            code_block_lines.append(line)
            i += 1
            continue

        stripped = line.strip()

        # 空行
        if not stripped:
            # 如果上一段不是空段落，添加空段落间距
            i += 1
            continue

        # 水平线
        if stripped == '---' or stripped == '***' or stripped == '___':
            p = doc.add_paragraph()
            pPr = p._p.get_or_add_pPr()
            pBdr = OxmlElement('w:pBdr')
            bottom = OxmlElement('w:bottom')
            bottom.set(qn('w:val'), 'single')
            bottom.set(qn('w:sz'), '6')
            bottom.set(qn('w:space'), '1')
            bottom.set(qn('w:color'), '999999')
            pBdr.append(bottom)
            pPr.append(pBdr)
            i += 1
            continue

        # 表格
        if stripped.startswith('|') and not stripped.startswith('| '):
            # 检查是否是表格起始行（下一行是分隔线）
            is_table = False
            if i + 1 < len(lines):
                next_line = lines[i + 1].strip()
                if re.match(r'^\|[-:\s|]+\|$', next_line):
                    is_table = True

            if is_table and i not in processed_tables:
                table, end_i = add_table_from_md(doc, lines, i)
                # 标记已处理
                for idx in range(i, end_i + 1):
                    processed_tables.add(idx)
                i = end_i + 1
                continue
            elif i in processed_tables:
                i += 1
                continue

        # 标题
        heading_match = re.match(r'^(#{1,9})\s+(.+?)(?:\s+#+)?$', stripped)
        if heading_match:
            level = len(heading_match.group(1))
            title_text = heading_match.group(2).strip()
            if level <= 6:
                p = doc.add_heading(title_text, level=level)
            else:
                p = doc.add_paragraph()
                run = p.add_run(title_text)
                run.bold = True
                run.font.size = Pt(14 - level)
            i += 1
            continue

        # 无序列表
        if re.match(r'^[-*+]\s+', stripped):
            list_text = re.sub(r'^[-*+]\s+', '', stripped)
            p = doc.add_paragraph(style='List Bullet')
            parse_inline_formatting(p, list_text)
            i += 1
            continue

        # 有序列表
        ol_match = re.match(r'^(\d+)\.\s+(.+)', stripped)
        if ol_match:
            list_text = ol_match.group(2)
            p = doc.add_paragraph(style='List Number')
            parse_inline_formatting(p, list_text)
            i += 1
            continue

        # 普通段落
        p = doc.add_paragraph()
        # 处理行内格式
        # 保护 markdown 链接: [text](url) -> text
        display_text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', stripped)
        parse_inline_formatting(p, display_text)
        i += 1

    # 设置标题字体
    for p in doc.paragraphs:
        if p.style.name.startswith('Heading'):
            for run in p.runs:
                run.font.name = '黑体'
                run.element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')

    doc.save(docx_path)
    print(f"报告已成功转换为: {docx_path}")


if __name__ == '__main__':
    md_path = sys.argv[1] if len(sys.argv) > 1 else '/Users/andrewli/Desktop/test/实验报告.md'
    docx_path = sys.argv[2] if len(sys.argv) > 2 else '/Users/andrewli/Desktop/test/实验报告.docx'
    convert_md_to_docx(md_path, docx_path)
