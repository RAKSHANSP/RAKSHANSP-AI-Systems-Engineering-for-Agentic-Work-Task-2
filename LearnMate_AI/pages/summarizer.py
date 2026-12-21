"""Module 7 – Smart Summarizer page for uploaded notes."""

from __future__ import annotations

import streamlit as st

from database import db
from prompts.prompt_templates import build_summary_prompt
from services.context_retriever import build_document_overview_excerpt, retrieve_relevant_context
from services.gemini_service import GeminiServiceError, generate_text, is_api_configured
from utils.ui import navigate_to, render_empty_state, render_hero

SUMMARY_MODES = [
    "Short summary",
    "Detailed summary",
    "Bullet-point summary",
    "Exam-oriented summary",
    "Important definitions",
    "Key concepts and formulas",
]


def render() -> None:
    render_hero(
        "Smart Summarizer 📝",
        "Generate concise revision sheets, bullet points, definitions, and exam-ready summaries from your uploaded notes.",
    )

    docs = db.list_documents()
    if not docs:
        render_empty_state(
            "No study notes uploaded",
            "Upload a PDF, DOCX, or TXT document first to create grounded summaries.",
        )
        if st.button("📄 Go to Upload Study Notes", type="primary"):
            navigate_to("Upload Study Notes")
        return

    doc_ids = [d["id"] for d in docs]
    default_id = st.session_state.get("selected_doc_id")
    idx = doc_ids.index(default_id) if default_id in doc_ids else 0

    selected_doc_id = st.selectbox(
        "Select Document to Summarize",
        options=doc_ids,
        index=idx,
        format_func=lambda i: next(f"{d['filename']} ({d['word_count']:,} words)" for d in docs if d["id"] == i),
    )
    st.session_state["selected_doc_id"] = selected_doc_id
    doc = db.get_document(selected_doc_id)

    c1, c2 = st.columns([1.4, 1])
    with c1:
        summary_type = st.selectbox("Summary Type", options=SUMMARY_MODES)
    with c2:
        focus_query = st.text_input(
            "Optional topic focus",
            placeholder="Leave blank to summarize the whole document",
        )

    if st.button("📝 Generate Summary", type="primary"):
        if not is_api_configured():
            st.error("Gemini API key is missing. Add `GEMINI_API_KEY` in `.env` or open Settings.")
            return

        if focus_query.strip():
            context_text, page_ref = retrieve_relevant_context(
                doc["extracted_text"],
                focus_query.strip(),
                max_chars=9000,
                top_k=6,
            )
        else:
            context_text = build_document_overview_excerpt(doc["extracted_text"], max_chars=9500)
            page_ref = f"Full Document ({doc['page_count']} page(s))" if len(doc["extracted_text"]) <= 9500 else "Representative Sections"

        prompt = build_summary_prompt(
            document_name=doc["filename"],
            summary_type=summary_type,
            context_text=context_text,
            page_reference=page_ref,
        )

        with st.spinner(f"Creating {summary_type.lower()}..."):
            try:
                summary_text = generate_text(prompt=prompt, temperature=0.3, use_cache=True)
            except GeminiServiceError as exc:
                st.error(exc.message)
                return

        st.session_state["last_summary"] = {
            "filename": doc["filename"],
            "summary_type": summary_type,
            "page_ref": page_ref,
            "content": summary_text,
        }
        db.log_activity(
            activity_type="summary_generated",
            activity_details=f"Generated '{summary_type}' for '{doc['filename']}'",
            document_id=selected_doc_id,
        )

    last = st.session_state.get("last_summary")
    if last:
        st.divider()
        st.markdown(
            f"### {last['summary_type']} — `{last['filename']}`  \n"
            f"<small style='color:#64748B'>Source scope: {last['page_ref']}</small>",
            unsafe_allow_html=True,
        )
        st.markdown(last["content"])

        d1, d2 = st.columns([1, 2])
        with d1:
            safe_name = last["summary_type"].lower().replace(" ", "_").replace("-", "_")
            st.download_button(
                "⬇️ Download Summary (.txt)",
                data=last["content"],
                file_name=f"{safe_name}.txt",
                mime="text/plain",
                use_container_width=True,
            )
        with d2:
            with st.expander("📋 View raw text to copy easily"):
                st.code(last["content"], language="markdown")
