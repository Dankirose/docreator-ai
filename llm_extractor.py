import json
import os
from typing import Any, Dict, Optional
from dotenv import load_dotenv
from gigachat import GigaChat
from gigachat.models import Chat, Function, FunctionParameters, Messages, MessagesRole
from schemas import UniversalDocument

load_dotenv()


def _resolve_json_schema_refs(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Разворачивает $defs/$ref в Pydantic-схеме в плоский JSON Schema для GigaChat Function Calling."""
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
    """Формирует строгую спецификацию инструмента напрямую из Pydantic-модели."""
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
    """Вызывает GigaChat с принудительным Function Calling (без текстовых примеров JSON в промпте)."""
    doc_tool = _get_document_tool()

    with GigaChat(
        credentials=os.getenv("GIGACHAT_CREDENTIALS"),
        verify_ssl_certs=False,
        scope="GIGACHAT_API_PERS",
        model="GigaChat-2",
    ) as giga:
        response = giga.chat(
            Chat(
                messages=[
                    Messages(role=MessagesRole.SYSTEM, content=system_instruction),
                    Messages(role=MessagesRole.USER, content=user_payload),
                ],
                functions=[doc_tool],
                function_call={"name": "build_structured_document"},
                temperature=0.15,
                max_tokens=4000,
            )
        )

        message = response.choices[0].message

        if message.function_call and message.function_call.arguments is not None:
            args = message.function_call.arguments
            if isinstance(args, str):
                args = json.loads(args)
            return UniversalDocument.model_validate(args)

        raw_text = (message.content or "").strip()
        start, end = raw_text.find("{"), raw_text.rfind("}")
        if start != -1 and end != -1:
            return UniversalDocument.model_validate_json(raw_text[start : end + 1])

        raise ValueError(f"Модель не вызвала функцию генерации документа. Ответ: {raw_text}")


def generate_universal_document(
    user_prompt: str, reference_text: Optional[str] = None
) -> UniversalDocument:
    """Генерация нового документа (с нуля или по корпоративному образцу)."""
    instruction = (
        "Ты AI-архитектор документации. Сформируй профессиональный документ по запросу пользователя "
        "и передай его структуру в функцию build_structured_document. "
        "Недостающие реквизиты обозначай плейсхолдерами вида [Указать данные]. "
        "Для этапов, смет и спецификаций используй таблицы."
    )

    if reference_text:
        instruction += (
            "\nСохрани структуру разделов, стиль и формат таблиц из приложенного образца, "
            "заменив содержание на новую задачу пользователя. "
            "Если в образце есть гриф утверждения (например, 'УТВЕРЖДАЮ', 'СОГЛАСОВАНО') или шапка адресата в начале текста, "
            "ОБЯЗАТЕЛЬНО перенеси его в поле header_right (с сохранением переносов строк).\n\n"
            f"=== ОБРАЗЕЦ ===\n{reference_text[:18000]}\n=== КОНЕЦ ОБРАЗЦА ==="
        )

    return _invoke_structured_llm(instruction, user_prompt)


def refine_universal_document(
    current_doc: UniversalDocument, edit_instruction: str
) -> UniversalDocument:
    """Точечная доработка существующего документа в режиме куратора."""
    instruction = (
        "Ты AI-куратор документации. Внеси запрошенные правки в переданный документ "
        "и вызови функцию build_structured_document с обновлённой версией. "
        "Сохраняй все существующие разделы и таблицы, которые пользователь не просил удалять."
    )
    payload = (
        f"Текущий документ:\n{current_doc.model_dump_json(indent=2)}\n\n"
        f"Правка пользователя:\n{edit_instruction}"
    )
    return _invoke_structured_llm(instruction, payload)
