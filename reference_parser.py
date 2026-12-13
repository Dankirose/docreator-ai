import io
import os
import re
from typing import Dict
from docx import Document
from pypdf import PdfReader

TEMPLATES_DIR = "templates"

DEFAULT_TEMPLATES: Dict[str, tuple[str, str]] = {
    "01_Tech_Spec_IT.md": (
        "📄 Техническое задание (ИТ / AI-проект)",
        """# ТЕХНИЧЕСКОЕ ЗАДАНИЕ
## 1. Общие сведения и цель проекта
Краткое описание системы, бизнес-цели и ожидаемый эффект.
## 2. Роли пользователей и сценарии использования (User Story)

| Роль | Сценарий | Ожидаемый результат |
| --- | --- | --- |
## 3. Функциональные требования
Перечень требований к модулям системы.
## 4. Нефункциональные требования и стек технологий
Требования к производительности, безопасности, архитектуре и стеку.
## 5. Этапы и календарный план реализации

| № этапа | Наименование работ | Срок | Артефакт / Результат |
| --- | --- | --- | --- |
""",
    ),
    "02_Backend_API_Spec.md": (
        "⚙️ Спецификация Backend, БД и API (Enterprise)",
        """# СПЕЦИФИКАЦИЯ РЕАЛИЗАЦИИ BACKEND И API
## 1. Введение и область применения
Описание сервиса и решаемой бизнес-задачи.
## 2. Архитектура и алгоритм работы
Описание компонентов, логики обработки и агрегации данных.
## 3. Проектирование базы данных (таблицы и поля)

| Название поля | Тип | Обязательность | Описание |
| --- | --- | --- | --- |
## 4. Спецификация методов API / Очередей сообщений

| Метод / Топик | Входные параметры | Выходные параметры | Обработка ошибок |
| --- | --- | --- | --- |
## 5. Пошаговый Roadmap задач для разработки

| Шаг | Компонент (БД / Backend / QA) | Описание задачи | Критерии приёмки |
| --- | --- | --- | --- |
""",
    ),
    "03_Integration_Spec.md": (
        "🔗 Спецификация интеграционного решения (RACI и сценарии)",
        """# СПЕЦИФИКАЦИЯ ИНТЕГРАЦИОННОГО РЕШЕНИЯ
## 1. Введение и бизнес-требования
Описание проблемы, цели доработки и ограничений.
## 2. Матрица ответственности (RACI)

| Задача | Руководитель проекта | Системный аналитик | Разработчик | Тестировщик |
| --- | --- | --- | --- | --- |
## 3. Описание интеграционных потоков и триггеров

| Сценарий | Источник | Приёмник | Триггерное событие | Передаваемые данные |
| --- | --- | --- | --- | --- |
## 4. Алгоритм реагирования на ошибки

| Код / Статус | Описание ошибки | Действие системы |
| --- | --- | --- |
""",
    ),
    "04_Project_Passport.md": (
        "🚀 Паспорт проектной деятельности",
        """# ПАСПОРТ ПРОЕКТА
## 1. Актуальность и проблематика
Обоснование необходимости проекта.
## 2. Цель, задачи и целевая аудитория
Измеримые цели, KPI и список задач.
## 3. План-график и ресурсы проекта

| Этап | Содержание работ | Сроки | Ожидаемый результат |
| --- | --- | --- | --- |
## 4. Риски и способы их минимизации

| Риск | Вероятность | Меры снижения |
| --- | --- | --- |
""",
    ),
}


def ensure_default_templates() -> None:
    """Создаёт базовый набор корпоративных шаблонов в папке templates/, если их ещё нет."""
    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    existing = os.listdir(TEMPLATES_DIR)
    if not existing:
        for filename, (_, content) in DEFAULT_TEMPLATES.items():
            filepath = os.path.join(TEMPLATES_DIR, filename)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(content.strip() + "\n")


def get_template_catalog() -> Dict[str, str]:
    """Возвращает словарь {Отображаемое_название: имя_файла} для выпадающего списка."""
    ensure_default_templates()
    supported = (".md", ".markdown", ".docx", ".pdf", ".txt")
    catalog: Dict[str, str] = {}

    for fname in sorted(os.listdir(TEMPLATES_DIR)):
        if not fname.lower().endswith(supported):
            continue
        if fname in DEFAULT_TEMPLATES:
            display_name = DEFAULT_TEMPLATES[fname][0]
        else:
            clean_title = os.path.splitext(fname)[0].replace("_", " ")
            display_name = f"📁 {clean_title} ({fname})"
        catalog[display_name] = fname

    return catalog


def save_uploaded_to_library(uploaded_file) -> str:
    """Сохраняет загруженный пользователем файл в папку templates/ для постоянного использования."""
    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    safe_name = os.path.basename(uploaded_file.name)
    dest_path = os.path.join(TEMPLATES_DIR, safe_name)
    uploaded_file.seek(0)
    with open(dest_path, "wb") as f:
        f.write(uploaded_file.read())
    uploaded_file.seek(0)
    return safe_name


def extract_text_from_reference(uploaded_file) -> str:
    """Извлекает текст и структуру (включая таблицы) из загруженного PDF, DOCX или MD."""
    filename = uploaded_file.name.lower()
    uploaded_file.seek(0)
    file_bytes = uploaded_file.read()

    if filename.endswith((".md", ".markdown", ".txt")):
        raw_md = file_bytes.decode("utf-8", errors="ignore")
        cleaned = re.sub(r"</?(div|span|details|summary|mark)[^>]*>", "", raw_md)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

    elif filename.endswith(".pdf"):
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

        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                continue
            if p.style and p.style.name.startswith("Heading"):
                blocks.append(f"## {text}")
            else:
                blocks.append(text)

        for t_idx, table in enumerate(doc.tables, start=1):
            rows_repr = []
            for row in table.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                rows_repr.append(" | ".join(cells))
            if rows_repr:
                blocks.append(f"\n[Таблица {t_idx} из образца]:\n" + "\n".join(rows_repr))

        return "\n".join(blocks)

    else:
        raise ValueError("Поддерживаются форматы: .pdf, .docx, .md, .txt")


def extract_text_from_path(filepath: str) -> str:
    """Читает файл-шаблон с диска и пропускает через общий парсер."""
    class _LocalFileWrapper:
        def __init__(self, path: str):
            self.name = os.path.basename(path)
            self._path = path

        def seek(self, pos: int) -> None:
            pass

        def read(self) -> bytes:
            with open(self._path, "rb") as f:
                return f.read()

    return extract_text_from_reference(_LocalFileWrapper(filepath))
