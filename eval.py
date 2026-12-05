import time
from typing import Callable, Tuple
from llm_extractor import generate_universal_document, refine_universal_document
from doc_builder import build_universal_docx
from schemas import UniversalDocument


def test_case_zero_shot_tz() -> Tuple[bool, str]:
    """Тест 1: Генерация ТЗ с нуля с таблицей этапов."""
    prompt = (
        "Составь техническое задание на разработку Telegram-бота для записи в автосервис. "
        "Обязательно включи таблицу этапов разработки на 3 недели."
    )
    doc = generate_universal_document(prompt)
    assert len(doc.sections) >= 2, "Слишком мало разделов в документе"
    has_table = any(s.table and len(s.table.rows) > 0 for s in doc.sections)
    assert has_table, "Модель не сформировала таблицу этапов"
    docx_path = build_universal_docx(doc)
    return True, f"Разделов: {len(doc.sections)}, файл собран: {docx_path}"


def test_case_reference_cloning() -> Tuple[bool, str]:
    """Тест 2: Клонирование структуры корпоративного образца."""
    sample_ref = """
    УТВЕРЖДАЮ
    Директор по инновациям ООО «ТехноПром»
    ПАСПОРТ ПРОЕКТА
    1. Актуальность и проблематика
    2. Цель и измеримые KPI
    3. План-график реализации
    [Таблица 1 из образца]:
    Этап | Срок | Ответственный
    """
    prompt = "Сделай паспорт проекта «AI-сортировщик резюме для HR-отдела» строго по образцу."
    doc = generate_universal_document(prompt, reference_text=sample_ref)
    assert len(doc.sections) >= 3, "Не сохранена структура из 3 разделов образца"
    assert doc.header_right is not None, "Не перенесён гриф утверждения из образца"
    return True, f"Категория: {doc.doc_category}, разделов: {len(doc.sections)}"


def test_case_curator_refinement() -> Tuple[bool, str]:
    """Тест 3: Итеративная правка без потери существующих разделов."""
    base_doc = UniversalDocument(
        doc_category="Паспорт проекта",
        file_slug="test_passport",
        title="ПАСПОРТ ПРОЕКТА",
        sections=[
            {"heading": "1. Цель проекта", "paragraphs": ["Автоматизация документооборота."]},
            {"heading": "2. Технологический стек", "bullet_points": ["Python", "GigaChat"]},
        ],
    )
    updated_doc = refine_universal_document(
        base_doc, "Добавь новый раздел '3. Оценка рисков' и не удаляй первые два раздела."
    )
    assert len(updated_doc.sections) >= 3, "Новый раздел не добавлен или старые удалены"
    return True, f"Разделов после правки: {len(updated_doc.sections)}"


def run_evals():
    tests: list[Tuple[str, Callable[[], Tuple[bool, str]]]] = [
        ("Zero-shot генерация ТЗ с таблицей", test_case_zero_shot_tz),
        ("Клонирование структуры образца", test_case_reference_cloning),
        ("Итеративная доработка (режим куратора)", test_case_curator_refinement),
    ]

    print("=== ЗАПУСК АВТОТЕСТОВ КАЧЕСТВА AFLINE ===\n")
    passed = 0
    for name, fn in tests:
        start = time.perf_counter()
        try:
            ok, details = fn()
            elapsed = time.perf_counter() - start
            if ok:
                passed += 1
                print(f"[PASS] {name} ({elapsed:.2f} сек) — {details}")
        except Exception as e:
            elapsed = time.perf_counter() - start
            print(f"[FAIL] {name} ({elapsed:.2f} сек) — Ошибка: {e}")

    print(f"\nИтог: {passed}/{len(tests)} тестов пройдено успешно.")


if __name__ == "__main__":
    run_evals()
