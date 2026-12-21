"""Module 6 – Real-Life Examples generator page."""

from __future__ import annotations

import streamlit as st

from database import db
from prompts.prompt_templates import build_real_life_examples_prompt
from services.context_retriever import retrieve_relevant_context
from services.gemini_service import GeminiServiceError, generate_text, is_api_configured
from utils.ui import render_hero


def render() -> None:
    render_hero(
        "Real-Life Examples 🌍",
        "Turn abstract academic theory into everyday, college, and industry examples plus memorable analogies.",
    )

    docs = db.list_documents()
    selected_doc = None
    doc_topics = []
    use_doc = False

    if docs:
        use_doc = st.checkbox("Link examples to an uploaded document (recommended)", value=True)
        if use_doc:
            doc_ids = [d["id"] for d in docs]
            default_id = st.session_state.get("selected_doc_id")
            idx = doc_ids.index(default_id) if default_id in doc_ids else 0
            selected_doc_id = st.selectbox(
                "Select document",
                options=doc_ids,
                index=idx,
                format_func=lambda i: next(d["filename"] for d in docs if d["id"] == i),
            )
            selected_doc = db.get_document(selected_doc_id)
            doc_topics = db.list_topics(document_id=selected_doc_id)

    topic_default = ""
    if doc_topics:
        picked = st.selectbox(
            "Select a topic from your notes (or enter a custom one)",
            options=["(Custom topic)"] + [t["topic_name"] for t in doc_topics],
        )
        if picked != "(Custom topic)":
            topic_default = picked

    topic_input = st.text_input(
        "Concept / Topic",
        value=topic_default,
        placeholder="e.g., Database Management System, Recursion, Deadlock",
    )

    if st.button("🌍 Generate Relatable Examples", type="primary"):
        topic_name = topic_input.strip()
        if not topic_name:
            st.warning("Please enter or select a topic first.")
            return
        if not is_api_configured():
            st.error("Gemini API key is missing. Add `GEMINI_API_KEY` in `.env` or open Settings.")
            return

        context_text = ""
        page_ref = ""
        doc_name = ""
        if use_doc and selected_doc:
            doc_name = selected_doc["filename"]
            context_text, page_ref = retrieve_relevant_context(
                selected_doc["extracted_text"],
                topic_name,
                max_chars=7500,
                top_k=4,
            )

        prompt = build_real_life_examples_prompt(
            topic_name=topic_name,
            document_name=doc_name,
            context_text=context_text,
            page_reference=page_ref,
        )

        with st.spinner(f"Building real-life examples for '{topic_name}'..."):
            try:
                result = generate_text(prompt=prompt, temperature=0.55, use_cache=True)
            except GeminiServiceError as exc:
                st.error(exc.message)
                return

        st.session_state["last_examples"] = {
            "topic": topic_name,
            "source": f"{doc_name} ({page_ref})" if doc_name else "General conceptual examples",
            "content": result,
        }
        db.log_activity(
            activity_type="examples_generated",
            activity_details=f"Generated real-life examples for '{topic_name}'",
            document_id=selected_doc["id"] if (use_doc and selected_doc) else None,
        )

    last = st.session_state.get("last_examples")
    if last:
        st.divider()
        st.markdown(
            f"**Topic:** {last['topic']}  \n"
            f"<small style='color:#64748B'>Source: {last['source']}</small>",
            unsafe_allow_html=True,
        )
        st.markdown(last["content"])
        st.download_button(
            "⬇️ Download Examples (.txt)",
            data=last["content"],
            file_name=f"{last['topic'].lower().replace(' ', '_')}_examples.txt",
            mime="text/plain",
        )
