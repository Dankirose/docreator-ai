import os
import streamlit as st
from schemas import UniversalDocument
from llm_extractor import generate_universal_document, refine_universal_document
from doc_builder import build_universal_docx
from reference_parser import extract_text_from_reference
from storage_manager import (
    list_projects,
    load_project,
    save_new_project,
    update_project_version,
    delete_project,
)

st.set_page_config(page_title="DoCreatorAI — AI Куратор документов", page_icon="📑", layout="wide")

# Инициализация состояния выбранного проекта
if "active_project_id" not in st.session_state:
    st.session_state.active_project_id = None

# --- БОКОВАЯ ПАНЕЛЬ: ИСТОРИЯ И КУРИРОВАНИЕ ПРОЕКТОВ ---
with st.sidebar:
    st.header("🗂 Мои документы")
    if st.button("➕ Создать новый документ", use_container_width=True, type="primary"):
        st.session_state.active_project_id = None
        st.rerun()

    st.divider()
    saved_projects = list_projects()

    if not saved_projects:
        st.caption("Пока нет сохранённых документов. Создайте первый!")
    else:
        for proj in saved_projects:
            is_selected = proj["id"] == st.session_state.active_project_id
            label = f"{'🟢 ' if is_selected else '📄 '}{proj['name']} (v{proj['version']})"
            if st.button(label, key=f"proj_{proj['id']}", use_container_width=True):
                st.session_state.active_project_id = proj["id"]
                st.rerun()

# --- ОСНОВНАЯ ОБЛАСТЬ ---
active_id = st.session_state.active_project_id

if active_id is None:
    # РЕЖИМ 1: СОЗДАНИЕ НОВОГО ДОКУМЕНТА
    st.title("📑 Создание нового документа")
    st.write("Опишите задачу с нуля или загрузите **PDF / DOCX образец** компании.")

    uploaded_ref = st.file_uploader(
        "📎 Прикрепите пример документа компании (необязательно):",
        type=["pdf", "docx"],
    )

    reference_text = None
    if uploaded_ref is not None:
        try:
            reference_text = extract_text_from_reference(uploaded_ref)
            st.success(f"Образец «{uploaded_ref.name}» считан ({len(reference_text)} симв.).")
        except Exception as e:
            st.error(f"Ошибка чтения файла: {e}")

    user_text = st.text_area(
        "Опишите новый проект или документ:",
        height=160,
        placeholder="Например: Создай техническую документацию по AI-проекту под названием DoCreatorAI...",
    )

    if st.button("Сгенерировать и сохранить в историю", type="primary"):
        if not user_text.strip():
            st.warning("Введите описание документа.")
        else:
            with st.spinner("GigaChat формирует документ и сохраняет в историю..."):
                try:
                    doc_data = generate_universal_document(user_text, reference_text=reference_text)
                    file_path = build_universal_docx(doc_data)
                    new_proj = save_new_project(doc_data, user_text, file_path)
                    st.session_state.active_project_id = new_proj["id"]
                    st.rerun()
                except Exception as e:
                    st.error(f"Ошибка генерации: {e}")

else:
    # РЕЖИМ 2: КУРИРОВАНИЕ И ДОРАБОТКА ВЫБРАННОГО ДОКУМЕНТА
    project = load_project(active_id)
    if not project:
        st.session_state.active_project_id = None
        st.rerun()

    current_doc = UniversalDocument.model_validate(project["current_doc"])

    col_title, col_del = st.columns([5, 1])
    with col_title:
        st.title(f"🛠 {project['name']}")
        st.caption(f"Версия: **v{project['version']}** | Обновлено: {project['updated_at']}")
    with col_del:
        if st.button("🗑 Удалить", help="Удалить проект из истории"):
            delete_project(active_id)
            st.session_state.active_project_id = None
            st.rerun()

    # Кнопка скачивания актуальной версии .docx
    docx_path = project.get("latest_docx")
    if docx_path and os.path.exists(docx_path):
        with open(docx_path, "rb") as f:
            st.download_button(
                label=f"⬇️ Скачать актуальную версию v{project['version']} (.docx)",
                data=f,
                file_name=f"{current_doc.file_slug}_v{project['version']}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                type="primary",
            )

    st.divider()

    # Предпросмотр структуры текущего документа
    with st.expander("📖 Просмотр содержания текущего документа", expanded=True):
        st.subheader(current_doc.title)
        if current_doc.subtitle:
            st.markdown(f"*{current_doc.subtitle}*")
        for sec in current_doc.sections:
            if sec.heading:
                st.markdown(f"**{sec.heading}**")
            for p in sec.paragraphs:
                st.write(p)
            for b in sec.bullet_points:
                st.markdown(f"- {b}")
            if sec.table and sec.table.headers:
                st.table([dict(zip(sec.table.headers, row)) for row in sec.table.rows if len(row) == len(sec.table.headers)])

    st.divider()

    # Чат куратора для внесения правок
    st.subheader("💬 Курирование и правки документа")
    for msg in project.get("chat_history", []):
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    edit_prompt = st.chat_input("Напишите, что изменить или добавить в этот документ...")
    if edit_prompt:
        with st.spinner("Вношу правки в документ и пересобираю Word-файл..."):
            try:
                updated_doc = refine_universal_document(current_doc, edit_prompt)
                new_docx_path = build_universal_docx(updated_doc)
                update_project_version(active_id, updated_doc, edit_prompt, new_docx_path)
                st.rerun()
            except Exception as e:
                st.error(f"Ошибка при обновлении документа: {e}")
