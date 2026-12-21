"""Module 2 – Upload Study Notes page (PDF, DOCX, TXT)."""

from __future__ import annotations

import streamlit as st

from database import db
from services.document_processor import DocumentProcessingError, process_uploaded_file
from utils.helpers import format_bytes
from utils.ui import navigate_to, render_empty_state, render_hero, render_kpi_card


def render() -> None:
    render_hero(
        "Upload Study Notes 📄",
        "Upload PDF, DOCX, or TXT lecture notes. LearnMate AI extracts, validates, and stores your notes securely in SQLite.",
    )

    st.markdown(
        """
        <div class="lm-card-blue">
            <strong>Supported formats:</strong> PDF (<code>.pdf</code>), Word (<code>.docx</code>), and Plain Text (<code>.txt</code>).<br>
            <small>Large documents are automatically chunked for relevant-context retrieval before sending to Gemini.</small>
        </div>
        """,
        unsafe_allow_html=True,
    )

    uploaded_file = st.file_uploader(
        "Choose your study notes file",
        type=["pdf", "docx", "txt"],
        help="Upload readable PDF, DOCX, or TXT files. Scanned image-only PDFs may require OCR.",
    )

    if uploaded_file is not None:
        raw_bytes = uploaded_file.getvalue()
        st.caption(f"Selected: **{uploaded_file.name}** ({format_bytes(len(raw_bytes))})")

        if st.button("⚡ Extract & Save Notes", type="primary"):
            with st.spinner("Extracting text and validating document..."):
                try:
                    processed = process_uploaded_file(uploaded_file.name, raw_bytes)
                except DocumentProcessingError as exc:
                    st.error(str(exc))
                else:
                    try:
                        doc_id = db.insert_document(
                            filename=processed.filename,
                            file_type=processed.file_type,
                            extracted_text=processed.extracted_text,
                            file_size_bytes=processed.file_size_bytes,
                            page_count=processed.page_count,
                            word_count=processed.word_count,
                            metadata=processed.metadata,
                        )
                    except db.DatabaseError as exc:
                        st.error(f"Could not save document to database: {exc}")
                    else:
                        st.session_state["selected_doc_id"] = doc_id
                        st.session_state.pop("selected_topic_id", None)
                        st.success(f"Saved **{processed.filename}** successfully!")
                        for warn in processed.warnings:
                            st.warning(warn)

                        m1, m2, m3, m4 = st.columns(4)
                        with m1:
                            render_kpi_card("Pages", processed.page_count, "Extracted/est.", accent="blue")
                        with m2:
                            render_kpi_card("Words", f"{processed.word_count:,}", "Indexed locally", accent="indigo")
                        with m3:
                            render_kpi_card("Characters", f"{processed.char_count:,}", "UTF-8 text", accent="purple")
                        with m4:
                            render_kpi_card("Lines", f"{processed.line_count:,}", processed.file_type.upper(), accent="green")

                        with st.expander("Preview Extracted Text", expanded=True):
                            preview = processed.extracted_text[:6000]
                            st.text_area(
                                "Extracted content",
                                value=preview,
                                height=260,
                                disabled=True,
                                label_visibility="collapsed",
                            )
                            if len(processed.extracted_text) > 6000:
                                st.caption(
                                    f"Showing first 6,000 of {processed.char_count:,} characters. "
                                    "Full text is stored in SQLite."
                                )

    st.divider()
    st.subheader("📚 Your Uploaded Documents")

    try:
        docs = db.list_documents()
    except db.DatabaseError as exc:
        st.error(f"Could not load uploaded documents: {exc}")
        return

    if not docs:
        render_empty_state(
            "Your study library is empty",
            "Upload a PDF, DOCX, or TXT file above to get started.",
        )
        return

    doc_options = {d["id"]: f"{d['filename']} ({d['file_type'].upper()}, {d['word_count']:,} words)" for d in docs}
    selected_id = st.selectbox(
        "Select a document to inspect, study, or delete",
        options=list(doc_options.keys()),
        format_func=lambda i: doc_options[i],
    )

    selected_doc = db.get_document(selected_id)
    if selected_doc:
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.metric("Type", selected_doc["file_type"].upper())
        with c2:
            st.metric("Pages", selected_doc["page_count"])
        with c3:
            st.metric("Words", f"{selected_doc['word_count']:,}")
        with c4:
            st.metric("Size", format_bytes(selected_doc["file_size_bytes"]))

        st.caption(f"Uploaded on: {selected_doc['upload_date']}")

        with st.expander("View Extracted Text"):
            st.text_area(
                "Document text",
                value=selected_doc["extracted_text"][:10000],
                height=280,
                disabled=True,
                label_visibility="collapsed",
            )
            if len(selected_doc["extracted_text"]) > 10000:
                st.caption("Showing first 10,000 characters. Full text is saved and chunked on demand.")

        act1, act2, act3 = st.columns([1.4, 1.4, 1])
        with act1:
            if st.button("🧠 Learn From This Document", type="primary", use_container_width=True):
                st.session_state["selected_doc_id"] = selected_id
                st.session_state.pop("selected_topic_id", None)
                navigate_to("Learn From Notes")
        with act2:
            if st.button("💬 Ask Doubts on This Doc", use_container_width=True):
                st.session_state["selected_doc_id"] = selected_id
                navigate_to("Ask AI Doubts")
        with act3:
            confirm_del = st.checkbox("Confirm delete", key=f"confirm_del_{selected_id}")
            if st.button("🗑️ Delete", disabled=not confirm_del, use_container_width=True):
                if db.delete_document(selected_id):
                    if st.session_state.get("selected_doc_id") == selected_id:
                        st.session_state.pop("selected_doc_id", None)
                        st.session_state.pop("selected_topic_id", None)
                    st.success("Document deleted.")
                    st.rerun()
                else:
                    st.error("Document could not be deleted.")
