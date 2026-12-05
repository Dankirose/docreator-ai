import json
import os
import uuid
from datetime import datetime
from typing import Dict, List, Optional
from schemas import UniversalDocument

STORAGE_DIR = "storage"


def _ensure_storage():
    os.makedirs(STORAGE_DIR, exist_ok=True)


def list_projects() -> List[Dict]:
    """Возвращает список всех сохранённых проектов, отсортированный по дате обновления."""
    _ensure_storage()
    projects = []
    for filename in os.listdir(STORAGE_DIR):
        if filename.endswith(".json"):
            filepath = os.path.join(STORAGE_DIR, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    projects.append({
                        "id": data["id"],
                        "name": data["name"],
                        "updated_at": data["updated_at"],
                        "version": data.get("version", 1),
                    })
            except Exception:
                continue
    return sorted(projects, key=lambda x: x["updated_at"], reverse=True)


def load_project(project_id: str) -> Optional[Dict]:
    """Загружает полные данные проекта по его ID."""
    filepath = os.path.join(STORAGE_DIR, f"{project_id}.json")
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def save_new_project(doc: UniversalDocument, initial_prompt: str, docx_path: str) -> Dict:
    """Создаёт новый проект в хранилище."""
    _ensure_storage()
    project_id = uuid.uuid4().hex[:8]
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    project_data = {
        "id": project_id,
        "name": f"{doc.doc_category}: {doc.subtitle or doc.title}"[:80],
        "created_at": now,
        "updated_at": now,
        "version": 1,
        "current_doc": doc.model_dump(),
        "latest_docx": docx_path,
        "chat_history": [
            {"role": "user", "content": initial_prompt},
            {"role": "assistant", "content": f"Создана версия v1 документа «{doc.doc_category}»."},
        ],
    }
    filepath = os.path.join(STORAGE_DIR, f"{project_id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(project_data, f, ensure_ascii=False, indent=2)
    return project_data


def update_project_version(
    project_id: str, updated_doc: UniversalDocument, edit_instruction: str, docx_path: str
) -> Dict:
    """Сохраняет обновлённую версию документа и записывает правку в историю."""
    project_data = load_project(project_id)
    if not project_data:
        raise ValueError("Проект не найден")

    new_version = project_data.get("version", 1) + 1
    project_data["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    project_data["version"] = new_version
    project_data["current_doc"] = updated_doc.model_dump()
    project_data["latest_docx"] = docx_path
    project_data["chat_history"].append({"role": "user", "content": edit_instruction})
    project_data["chat_history"].append({
        "role": "assistant",
        "content": f"Документ обновлён до версии v{new_version} с учётом ваших правок.",
    })

    filepath = os.path.join(STORAGE_DIR, f"{project_id}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(project_data, f, ensure_ascii=False, indent=2)
    return project_data


def delete_project(project_id: str):
    """Удаляет проект из истории."""
    filepath = os.path.join(STORAGE_DIR, f"{project_id}.json")
    if os.path.exists(filepath):
        os.remove(filepath)
