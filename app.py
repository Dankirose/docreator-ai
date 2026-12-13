import os
import streamlit as st
from schemas import UniversalDocument
from llm_extractor import generate_universal_document, refine_universal_document
from doc_builder import build_universal_docx, build_universal_md
from reference_parser import extract_text_from_reference
from storage_manager import (
    list_projects,
    load_project,
    save_new_project,
    update_project_version,
    delete_project,
)

st.set_page_config(page_title="DoCreatorAI — AI Куратор документов", page_icon="📑", layout="wide")

st.markdown(
    """
    <style>
        .stAppDeployButton {display: none;}
        #MainMenu {visibility: hidden;}
    </style>
    """,
    unsafe_allow_html=True,
)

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
    st.title("📑 DoCreatorAI — Генератор технической и проектной документации")
    st.write("Выберите режим работы, вставьте описание задачи из трекера и при необходимости прикрепите связанные материалы.")

    doc_mode = st.radio(
        "Режим генерации:",
        options=["tech_review", "standard"],
        format_func=lambda x: (
            "🧠 Системный аналитик (единый вшитый стандарт: Требования + Архитектура + Roadmap)"
            if x == "tech_review"
            else "📄 Свободный документ (ТЗ, паспорт проекта, договор, заявление)"
        ),
        horizontal=True,
    )

    uploaded_refs = st.file_uploader(
        "📎 Прикрепить дополнительные материалы / связанные задачи (PDF, DOCX, MD, TXT — необязательно):",
        type=["pdf", "docx", "md", "txt"],
        accept_multiple_files=True,
    )

    reference_parts = []
    if uploaded_refs:
        for up_file in uploaded_refs:
            try:
                up_text = extract_text_from_reference(up_file)
                reference_parts.append(f"--- ПРИЛОЖЕННЫЙ ФАЙЛ ({up_file.name}) ---\n{up_text}")
            except Exception as e:
                st.error(f"Ошибка чтения {up_file.name}: {e}")
        st.caption(f"Подключено дополнительных файлов: {len(uploaded_refs)}")

    reference_text = "\n\n".join(reference_parts) if reference_parts else None

    user_text = st.text_area(
        "Описание задачи, User Story, критериев приёмки и связанных тикетов:",
        height=200,
        placeholder="Вставьте описание задачи (например, ФТ-4 или ФТ-16), связанные User Story, ограничения и примеры...",
    )

    if st.button("Сгенерировать и сохранить в историю", type="primary"):
        if not user_text.strip():
            st.warning("Введите описание задачи или документа.")
        else:
            with st.spinner("GigaChat анализирует требования по корпоративному стандарту..."):
                try:
                    doc_data = generate_universal_document(
                        user_text, reference_text=reference_text, mode=doc_mode
                    )
                    file_path = build_universal_docx(doc_data)
                    new_proj = save_new_project(doc_data, user_text, file_path)
                    st.session_state.active_project_id = new_proj["id"]
                    st.rerun()
                except Exception as e:
                    st.error(f"Ошибка генерации: {e}")

else:
    project = load_project(active_id)
    if not project:
        st.session_state.active_project_id = None
        st.rerun()

    current_doc = UniversalDocument.model_validate(project["current_doc"])

    col_title, col_del = st.columns([6, 1])
    with col_title:
        st.title(f"🛠 {project['name']}")
        st.caption(f"Версия: **v{project['version']}** | Обновлено: {project['updated_at']}")
    with col_del:
        if st.button("🗑 Удалить", help="Удалить проект из истории"):
            delete_project(active_id)
            st.session_state.active_project_id = None
            st.rerun()

    col_dl_docx, col_dl_md = st.columns(2)
    with col_dl_docx:
        docx_path = project.get("latest_docx")
        if docx_path and os.path.exists(docx_path):
            with open(docx_path, "rb") as f:
                st.download_button(
                    label=f"⬇️ Скачать Word v{project['version']} (.docx)",
                    data=f,
                    file_name=f"{current_doc.file_slug}_v{project['version']}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    use_container_width=True,
                )
    with col_dl_md:
        md_path = build_universal_md(current_doc)
        if os.path.exists(md_path):
            with open(md_path, "rb") as f:
                st.download_button(
                    label=f"📝 Скачать для Wiki v{project['version']} (.md)",
                    data=f,
                    file_name=f"{current_doc.file_slug}_v{project['version']}.md",
                    mime="text/markdown",
                    use_container_width=True,
                )

    st.divider()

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
                st.table(
                    [
                        dict(zip(sec.table.headers, row))
                        for row in sec.table.rows
                        if len(row) == len(sec.table.headers)
                    ]
                )

    st.divider()

    st.subheader("💬 Курирование и правки документа")
    for msg in project.get("chat_history", []):
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    edit_prompt = st.chat_input("Напишите, что изменить или добавить в этот документ...")
    if edit_prompt:
        with st.spinner("Вношу правки в документ и пересобираю файлы..."):
            try:
                updated_doc = refine_universal_document(current_doc, edit_prompt)
                new_docx_path = build_universal_docx(updated_doc)
                update_project_version(active_id, updated_doc, edit_prompt, new_docx_path)
                st.rerun()
            except Exception as e:
                st.error(f"Ошибка при обновлении документа: {e}")