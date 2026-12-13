from typing import Any, List, Optional
from pydantic import BaseModel, Field, field_validator


def _flatten_to_strings(items: Any) -> List[str]:
    """Превращает вложенные словари/списки от LLM в аккуратные текстовые строки."""
    if not items:
        return []
    if not isinstance(items, list):
        items = [items]

    result = []
    for item in items:
        if isinstance(item, str):
            if item.strip():
                result.append(item.strip())
        elif isinstance(item, dict):
            parts = []
            for v in item.values():
                if isinstance(v, list):
                    parts.append(", ".join(str(x) for x in v if x))
                elif v:
                    parts.append(str(v).strip())
            if parts:
                result.append(": ".join(parts))
        else:
            result.append(str(item))
    return result


class DocumentTable(BaseModel):
    headers: List[str] = Field(description="Заголовки столбцов таблицы")
    rows: List[List[str]] = Field(description="Строки таблицы (список списков значений)")

    @field_validator("headers", mode="before")
    @classmethod
    def normalize_headers(cls, v: Any) -> List[str]:
        return [str(h) for h in (v or [])]

    @field_validator("rows", mode="before")
    @classmethod
    def normalize_rows(cls, v: Any) -> List[List[str]]:
        if not v:
            return []
        return [["" if cell is None else str(cell) for cell in row] for row in v]


class DocumentSection(BaseModel):
    heading: Optional[str] = Field(default=None, description="Заголовок раздела")
    paragraphs: List[str] = Field(
        default_factory=list,
        description="Отдельные абзацы текста (каждый абзац — отдельный элемент списка, не склеивай весь раздел в одну строку и не вставляй сюда таблицы Markdown)",
    )
    bullet_points: List[str] = Field(default_factory=list, description="Маркированный список строк")
    table: Optional[DocumentTable] = Field(
        default=None,
        description="Таблица с заголовками headers и заполненными строками rows (ОБЯЗАТЕЛЬНО используй таблицу для RACI-матрицы, проектирования БД, API и Roadmap задач)",
    )


class UniversalDocument(BaseModel):
    doc_category: str = Field(description="Тип документа")
    file_slug: str = Field(description="Короткое имя файла латиницей без пробелов")
    header_right: Optional[str] = Field(
        default=None,
        description=(
            "Правый верхний блок шапки документа (грифы 'УТВЕРЖДАЮ', 'СОГЛАСОВАНО', "
            "должность и ФИО руководителя, или блок 'Кому / От кого'). "
            "ОБЯЗАТЕЛЬНО заполняй это поле, если в приложенном образце или запросе есть гриф утверждения или шапка справа."
        ),
    )
    title: str = Field(description="Главный заголовок документа")
    subtitle: Optional[str] = Field(default=None, description="Подзаголовок или номер/дата документа")
    sections: List[DocumentSection] = Field(description="Основные разделы документа")
    footer_signatures: List[str] = Field(default_factory=list, description="Строки для подписей")

    @field_validator("footer_signatures", mode="before")
    @classmethod
    def normalize_signatures(cls, v: Any) -> List[str]:
        return _flatten_to_strings(v)
