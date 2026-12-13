import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional
import streamlit as st
from dotenv import load_dotenv
from gigachat import GigaChat
from gigachat.models import Chat, Function, FunctionParameters, Messages, MessagesRole
from json_repair import repair_json
from schemas import DocumentSection, UniversalDocument

load_dotenv()

# Поддержка облачных секретов при деплое в Streamlit Community Cloud
if not os.getenv("GIGACHAT_CREDENTIALS"):
    try:
        if "GIGACHAT_CREDENTIALS" in st.secrets:
            os.environ["GIGACHAT_CREDENTIALS"] = st.secrets["GIGACHAT_CREDENTIALS"]
    except Exception:
        pass

MODEL_NAME = "GigaChat-2"

# Пять независимых разделов корпоративного стандарта (генерируются параллельно без обрезания токенов)
ENTERPRISE_SECTIONS_SPEC = [
    {
        "heading": "Раздел 1. Введение и общие сведения",
        "prompt": (
            "Сформируй Раздел 1: Введение и общие сведения.\n"
            "- В paragraphs распиши 1.1 Назначение и область применения (конкретная система, модуль, суть доработки и связанные задачи из трекера).\n"
            "- В table обязательно сделай Глоссарий терминов и сокращений из задачи (столбцы: ['Термин / Сокращение', 'Расшифровка и контекст в задаче'])."
        ),
    },
    {
        "heading": "Раздел 2. Бизнес-требования, роли и сценарии (User Story & Use Case)",
        "prompt": (
            "Сформируй Раздел 2: Бизнес-требования, роли и сценарии.\n"
            "- В paragraphs опиши 2.1 Проблему, цель разработки и ожидаемый эффект.\n"
            "- В bullet_points перечисли 2.2 Роли пользователей, предусловия и все бизнес-ограничения (кому отправлять, кому не отправлять), а также 2.3 User Story и все критерии приёмки.\n"
            "- В table обязательно оформи 2.4 Сценарий использования (Use Case) со столбцами: ['Параметр', 'Описание'] и строками: Участники (Акторы), Предусловие, Триггер, Пошаговый основной сценарий, Альтернативные сценарии и исключения, Ожидаемый результат."
        ),
    },
    {
        "heading": "Раздел 3. Архитектура и техническое решение (Backend и БД)",
        "prompt": (
            "Сформируй Раздел 3: Архитектура и техническое решение.\n"
            "- В paragraphs подробно опиши 3.1 Компонентную архитектуру и алгоритм работы Backend (как собираются данные, группировка/агрегация по эксперту, защита от дублей) и 3.3 Спецификацию уведомлений (триггер, payload и точный пример текста и темы письма со всеми полями).\n"
            "- В bullet_points опиши 3.4 Обработку ошибок и граничных случаев.\n"
            "- В table обязательно спроектируй 3.2 Изменения в базе данных со столбцами: ['Сущность / Таблица', 'Название поля', 'Тип данных', 'Описание и связи (PK/FK)']."
        ),
    },
    {
        "heading": "Раздел 4. Пошаговый Roadmap задач для разработки и тестирования",
        "prompt": (
            "Сформируй Раздел 4: Пошаговый Roadmap задач для разработки и тестирования.\n"
            "- В paragraphs дай краткое резюме порядка внедрения ('сперва делаем X, затем Y').\n"
            "- В table обязательно составь детальную пошаговую декомпозицию задач для разработчиков (минимум 4–6 шагов: БД -> Backend-выборка и группировка -> Шаблон и сервис уведомлений -> QA и тестирование граничных случаев) со столбцами: ['№ шага', 'Компонент (БД / Backend / Уведомления / QA)', 'Детальная формулировка задачи для разработчика', 'Критерии приёмки (DoD)']."
        ),
    },
    {
        "heading": "Раздел 5. Матрица трассировки требований (Traceability Matrix / RTM)",
        "prompt": (
            "Сформируй Раздел 5: Матрица трассировки требований (RTM).\n"
            "- В paragraphs поясни назначение матрицы связей от бизнес-требований до тестов.\n"
            "- В table обязательно построй сквозную матрицу трассировки для каждого требования, ограничения и критерия приёмки со столбцами: ['ID / Код требования (ФТ, US)', 'Суть бизнес-требования', 'Компонент реализации (БД / Backend / Письмо)', 'Шаг в Roadmap', 'Сценарий проверки (QA)']."
        ),
    },
]

def _get_client() -> GigaChat:
    return GigaChat(
        credentials=os.getenv("GIGACHAT_CREDENTIALS"),
        verify_ssl_certs=False,
        scope="GIGACHAT_API_PERS",
        model=MODEL_NAME,
    )

def _first_choice_message(response: Any) -> Any:
    return next(iter(response.choices)).message

def _parse_repaired_json(raw_text: str) -> Any:
    start, end = raw_text.find("{"), raw_text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"Модель не вернула JSON. Ответ: {raw_text[:400]}")
    repaired = repair_json(raw_text[start : end + 1], return_objects=True)
    if isinstance(repaired, list) and repaired:
        repaired = repaired[0]
    return repaired

def _resolve_json_schema_refs(schema: Dict[str, Any]) -> Dict[str, Any]:
    defs = schema.get("$defs", {})

    def _resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                ref_name = node["$ref"].split("/")[-1]
                resolved = dict(defs.get(ref_name, {}))
                if "description" in node and "description" not in resolved:
                    resolved["description"] = node["description"]
                return _resolve(resolved)
            if "anyOf" in node:
                non_null = [item for item in node["anyOf"] if item.get("type") != "null"]
                if non_null:
                    merged = dict(non_null[0])
                    if "description" in node:
                        merged["description"] = node["description"]
                    return _resolve(merged)
            return {k: _resolve(v) for k, v in node.items() if k != "$defs"}
        elif isinstance(node, list):
            return [_resolve(item) for item in node]
        return node

    return _resolve(schema)

def _get_document_tool() -> Function:
    raw_schema = UniversalDocument.model_json_schema()
    clean_schema = _resolve_json_schema_refs(raw_schema)
    return Function(
        name="build_structured_document",
        description="Создаёт и сохраняет структурированный документ по заданной схеме.",
        parameters=FunctionParameters(
            type="object",
            properties=clean_schema.get("properties", {}),
            required=clean_schema.get("required", []),
        ),
    )

def _invoke_structured_llm(system_instruction: str, user_payload: str) -> UniversalDocument:
    doc_tool = _get_document_tool()
    with _get_client() as giga:
        response = giga.chat(
            Chat(
                messages=[
                    Messages(role=MessagesRole.SYSTEM, content=system_instruction),
                    Messages(role=MessagesRole.USER, content=user_payload),
                ],
                functions=[doc_tool],
                function_call={"name": "build_structured_document"},
                temperature=0.15,
                max_tokens=4096,
            )
        )
        message = response.choices[0].message
        if message.function_call and message.function_call.arguments is not None:
            args = message.function_call.arguments
            if isinstance(args, str):
                args = _parse_repaired_json(args)
            return UniversalDocument.model_validate(args)

        parsed = _parse_repaired_json(message.content or "")
        return UniversalDocument.model_validate(parsed)

def _invoke_long_json_llm(system_instruction: str, user_payload: str) -> UniversalDocument:
    schema_hint = (
        '\n\nВерни ответ СТРОГО в виде одного валидного JSON-объекта без markdown-обёрток ```json и пояснений. '
        "Формат ключей:\n"
        '{"doc_category": "...", "file_slug": "...", "header_right": "...", "title": "...", "subtitle": "...", '
        '"sections": [{"heading": "...", "paragraphs": ["..."], "bullet_points": ["..."], '
        '"table": {"headers": ["..."], "rows": [["..."]]}}], "footer_signatures": ["..."]}'
    )
    with _get_client() as giga:
        response = giga.chat(
            Chat(
                messages=[
                    Messages(role=MessagesRole.SYSTEM, content=system_instruction + schema_hint),
                    Messages(role=MessagesRole.USER, content=user_payload),
                ],
                temperature=0.15,
                max_tokens=8192,
            )
        )
        parsed = _parse_repaired_json(response.choices[0].message.content or "")
        return UniversalDocument.model_validate(parsed)

def _run_deep_analysis(user_prompt: str, reference_text: Optional[str] = None) -> str:
    """Этап 1: Глубокий технический разбор бизнес-требований, архитектуры, Roadmap и RTM."""
    analyst_prompt = (
        "Ты ведущий системный и бизнес-аналитик Enterprise-систем. Изучи описание задач из трекера.\n"
        "ВАЖНО: Если пользователь привёл в скобках или в конце другую задачу 'для примера' — "
        "используй её ТОЛЬКО как образец стиля декомпозиции, НЕ смешивай её с основной задачей!\n\n"
        "Напиши подробный, исчерпывающий разбор основной задачи по 5 пунктам:\n"
        "1. Введение, цели, глоссарий терминов.\n"
        "2. Бизнес-требования, роли, предусловия, ограничения, User Story, критерии приёмки и Use Case.\n"
        "3. Архитектура Backend (алгоритм выборки и группировки данных), таблицы и поля БД (с типами и ключами), "
        "точный шаблон письма/уведомления со всеми обязательными полями, обработка ошибок.\n"
        "4. Пошаговый Roadmap задач для разработчиков (БД -> Backend -> Уведомления -> QA) с критериями приёмки.\n"
        "5. Матрица трассировки требований (RTM): связь каждого требования/ограничения с компонентом, шагом Roadmap и тестом."
    )
    full_input = user_prompt
    if reference_text:
        full_input += f"\n\n=== ДОПОЛНИТЕЛЬНЫЕ МАТЕРИАЛЫ ===\n{reference_text[:15000]}"

    with _get_client() as giga:
        response = giga.chat(
            Chat(
                messages=[
                    Messages(role=MessagesRole.SYSTEM, content=analyst_prompt),
                    Messages(role=MessagesRole.USER, content=full_input),
                ],
                temperature=0.2,
                max_tokens=8192,
            )
        )
        message = _first_choice_message(response)
        return (message.content or "").strip()

def _generate_single_section(
    giga: GigaChat, section_spec: Dict[str, str], deep_analysis: str
) -> DocumentSection:
    """Генерирует один конкретный раздел стандарта через единый авторизованный клиент."""
    sys_msg = (
        "Ты системный аналитик. На основе готового инженерного анализа заполни ТОЛЬКО ОДИН запрошенный раздел документа.\n"
        "Верни СТРОГО один JSON-объект раздела без markdown-обёрток:\n"
        '{"heading": "Название раздела", "paragraphs": ["Абзац 1...", "Абзац 2..."], '
        '"bullet_points": ["Пункт 1..."], "table": {"headers": ["Кол 1", "Кол 2"], "rows": [["Знач 1", "Знач 2"]]}}\n'
        "Пиши максимально подробно и конкретно, без общих фраз-заглушек."
    )
    user_msg = (
        f"Заполни раздел: {section_spec['heading']}\n"
        f"Инструкция по наполнению:\n{section_spec['prompt']}\n\n"
        f"=== ИНЖЕНЕРНЫЙ АНАЛИЗ ЗАДАЧИ ===\n{deep_analysis}"
    )
    response = giga.chat(
        Chat(
            messages=[
                Messages(role=MessagesRole.SYSTEM, content=sys_msg),
                Messages(role=MessagesRole.USER, content=user_msg),
            ],
            temperature=0.15,
            max_tokens=4096,
        )
    )
    message = _first_choice_message(response)
    parsed = _parse_repaired_json(message.content or "")
    if "heading" not in parsed or not parsed["heading"]:
        parsed["heading"] = section_spec["heading"]
    return DocumentSection.model_validate(parsed)


def generate_universal_document(
    user_prompt: str,
    reference_text: Optional[str] = None,
    mode: str = "standard",
) -> UniversalDocument:
    """Генерация документа: стандартного или через посекционный конвейер системного аналитика."""
    if mode == "tech_review":
        deep_analysis = _run_deep_analysis(user_prompt, reference_text)
        sections: List[DocumentSection] = []

        # Используем единую сессию giga, чтобы не превышать rate limit авторизации (429)
        with _get_client() as giga:
            for spec in ENTERPRISE_SECTIONS_SPEC:
                time.sleep(0.4)
                section = _generate_single_section(giga, spec, deep_analysis)
                sections.append(section)

        first_line = next((line.strip() for line in user_prompt.splitlines() if line.strip()), "Спецификация")
        short_subtitle = first_line[:110] + ("..." if len(first_line) > 110 else "")

        return UniversalDocument(
            doc_category="Спецификация БА / СА + RTM",
            file_slug="enterprise_spec_rtm",
            header_right="УТВЕРЖДАЮ\nРуководитель проекта\n___________ / [ФИО] /",
            title="ТЕХНИЧЕСКАЯ СПЕЦИФИКАЦИЯ И ДОРОЖНАЯ КАРТА РЕАЛИЗАЦИИ",
            subtitle=short_subtitle,
            sections=sections,
            footer_signatures=[
                "Системный аналитик: _________________ / [ФИО] /",
                "Технический лид: _________________ / [ФИО] /",
            ],
        )

    instruction = (
        "Ты AI-архитектор документации. Сформируй профессиональный документ по запросу пользователя "
        "и передай его структуру в функцию build_structured_document. "
        "Недостающие реквизиты обозначай плейсхолдерами вида [Указать данные]. "
        "Для этапов, смет и спецификаций используй таблицы."
    )
    if reference_text:
        instruction += (
            "\n\nДополнительный контекст из приложенных файлов:\n"
            f"=== ДОПОЛНИТЕЛЬНЫЙ КОНТЕКСТ ===\n{reference_text[:18000]}\n=== КОНЕЦ КОНТЕКСТА ==="
        )

    return _invoke_structured_llm(instruction, user_prompt)

def refine_universal_document(
    current_doc: UniversalDocument, edit_instruction: str
) -> UniversalDocument:
    """Точечная доработка существующего документа в режиме куратора."""
    instruction = (
        "Ты AI-куратор документации. Внеси запрошенные правки в переданный JSON-документ "
        "и верни обновлённую полную версию документа в том же JSON-формате. "
        "Сохраняй все существующие разделы и таблицы, которые пользователь не просил удалять."
    )
    payload = (
        f"Текущий документ:\n{current_doc.model_dump_json(indent=2)}\n\n"
        f"Правка пользователя:\n{edit_instruction}"
    )
    return _invoke_long_json_llm(instruction, payload)
