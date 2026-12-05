import io
from docx import Document
from pypdf import PdfReader


def extract_text_from_reference(uploaded_file) -> str:
    """Извлекает текст и структуру (включая таблицы) из загруженного PDF или DOCX."""
    filename = uploaded_file.name.lower()
    file_bytes = uploaded_file.read()

    if filename.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(file_bytes))
        pages_text = []
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                pages_text.append(f"--- Страница {i} ---\n{text.strip()}")
        return "\n\n".join(pages_text)

    elif filename.endswith(".docx"):
        doc = Document(io.BytesIO(file_bytes))
        blocks = []

        # Извлекаем абзацы с сохранением уровней заголовков
        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                continue
            if p.style and p.style.name.startswith("Heading"):
                blocks.append(f"## {text}")
            else:
                blocks.append(text)

        # Извлекаем таблицы из образца, чтобы модель видела их столбцы и формат
        for t_idx, table in enumerate(doc.tables, start=1):
            rows_repr = []
            for row in table.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                rows_repr.append(" | ".join(cells))
            if rows_repr:
                blocks.append(f"\n[Таблица {t_idx} из образца]:\n" + "\n".join(rows_repr))

        return "\n".join(blocks)

    else:
        raise ValueError("Поддерживаются только файлы форматов .pdf и .docx")
