import os
import re
from datetime import datetime
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from schemas import UniversalDocument

def build_universal_docx(data: UniversalDocument) -> str:
    """Генерирует отформатированный Word-документ (.docx) из структуры UniversalDocument."""
    os.makedirs("output", exist_ok=True)
    doc = Document()

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)

    # 1. Правая шапка (если есть)
    if data.header_right:
        p_header = doc.add_paragraph(data.header_right)
        p_header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_header.paragraph_format.left_indent = Inches(3.2)
        p_header.paragraph_format.space_after = Pt(14)

    # 2. Главный заголовок
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_title = p_title.add_run(data.title.upper())
    run_title.bold = True
    run_title.font.size = Pt(14)
    p_title.paragraph_format.space_after = Pt(4 if data.subtitle else 12)

    # 3. Подзаголовок (если есть)
    if data.subtitle:
        p_sub = doc.add_paragraph()
        p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run_sub = p_sub.add_run(data.subtitle)
        run_sub.italic = True
        run_sub.font.size = Pt(12)
        p_sub.paragraph_format.space_after = Pt(14)

    # 4. Основные разделы документа
    for section in data.sections:
        if section.heading:
            p_sec = doc.add_paragraph()
            run_sec = p_sec.add_run(section.heading)
            run_sec.bold = True
            run_sec.font.size = Pt(12)
            p_sec.paragraph_format.space_before = Pt(10)
            p_sec.paragraph_format.space_after = Pt(4)

        for text in section.paragraphs:
            p = doc.add_paragraph(text)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.first_line_indent = Inches(0.3)
            p.paragraph_format.space_after = Pt(6)

        for bullet in section.bullet_points:
            p_bullet = doc.add_paragraph(bullet, style="List Bullet")
            p_bullet.paragraph_format.space_after = Pt(3)

        # Отрисовываем таблицу только если есть и заголовки, и заполненные строки
        if section.table and section.table.headers and section.table.rows:
            cols_count = len(section.table.headers)
            table = doc.add_table(rows=1, cols=cols_count)
            table.style = "Table Grid"

            hdr_cells = table.rows[0].cells
            for idx, header_text in enumerate(section.table.headers):
                hdr_cells[idx].text = str(header_text)
                for p in hdr_cells[idx].paragraphs:
                    for r in p.runs:
                        r.bold = True

            for row_data in section.table.rows:
                row_cells = table.add_row().cells
                for idx in range(min(cols_count, len(row_data))):
                    row_cells[idx].text = str(row_data[idx])

            doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # 5. Подписи внизу документа
    if data.footer_signatures:
        p_space = doc.add_paragraph()
        p_space.paragraph_format.space_before = Pt(16)
        for sig in data.footer_signatures:
            p_sig = doc.add_paragraph(sig)
            p_sig.paragraph_format.space_after = Pt(6)

    safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", data.file_slug or "document")
    filename = f"output/{safe_slug}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
    doc.save(filename)
    return filename

def build_universal_md(data: UniversalDocument) -> str:
    """Генерирует чистый корпоративный Markdown-файл (.md) для GitLab Wiki / Confluence."""
    os.makedirs("output", exist_ok=True)
    lines = ["[[_TOC_]]\n"]

    if data.header_right:
        lines.append(f"> {data.header_right.replace(chr(10), '  ' + chr(10) + '> ')}\n")

    lines.append(f"# {data.title}\n")
    if data.subtitle:
        lines.append(f"*{data.subtitle}*\n")

    for section in data.sections:
        if section.heading:
            lines.append(f"## {section.heading}\n")
        for p in section.paragraphs:
            lines.append(f"{p}\n")
        for b in section.bullet_points:
            lines.append(f"* {b}")
        if section.bullet_points:
            lines.append("")

        if section.table and section.table.headers and section.table.rows:
            headers = section.table.headers
            lines.append("| " + " | ".join(str(h) for h in headers) + " |")
            lines.append("| " + " | ".join("---" for _ in headers) + " |")
            for row in section.table.rows:
                padded = list(row) + [""] * (len(headers) - len(row))
                lines.append("| " + " | ".join(str(c).replace("\n", " ") for c in padded[:len(headers)]) + " |")
            lines.append("")

    if data.footer_signatures:
        lines.append("---\n")
        for sig in data.footer_signatures:
            lines.append(f"**{sig}**  ")

    safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", data.file_slug or "document")
    md_path = f"output/{safe_slug}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return md_path