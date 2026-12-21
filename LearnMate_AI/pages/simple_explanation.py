"""Module 5 – Simple Explanation page with difficulty and length controls."""

from __future__ import annotations

import streamlit as st

from database import db
from prompts.prompt_templates import build_simple_explanation_prompt
from services.context_retriever import retrieve_relevant_context
from services.gemini_service import GeminiServiceError, generate_text, is_api_configured
from utils.ui import render_hero


def render() -> None:
    render_hero(
        "Simple Explanation ✨",
        "Get tailored explanations at the exact difficulty level and length you prefer.",
    )

    docs = db.list_documents()
    use_doc = False
    selected_doc = None
    doc_topics = []

    if docs:
        use_doc = st.checkbox("Ground explanation in an uploaded document (recommended)", value=True)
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
            "Choose a topic from your notes (or type a custom one below)",
            options=["(Custom topic)"] + [t["topic_name"] for t in doc_topics],
        )
        if picked != "(Custom topic)":
            topic_default = picked

    topic_input = st.text_input(
        "Topic to explain",
        value=topic_default,
        placeholder="e.g., Normalization in DBMS, Gradient Descent, Polymorphism",
    )

    c1, c2 = st.columns(2)
    with c1:
        default_diff = db.get_setting("default_difficulty", "Beginner")
        diff_opts = ["Beginner", "Intermediate", "Advanced"]
        diff_idx = diff_opts.index(default_diff) if default_diff in diff_opts else 0
        difficulty = st.radio("Explanation Difficulty", options=diff_opts, index=diff_idx, horizontal=True)
    with c2:
        default_len = db.get_setting("default_length", "Medium")
        len_opts = ["Short", "Medium", "Detailed"]
        len_idx = len_opts.index(default_len) if default_len in len_opts else 1
        length = st.radio("Explanation Length", options=len_opts, index=len_idx, horizontal=True)

    if st.button("✨ Generate Simple Explanation", type="primary"):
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

        prompt = build_simple_explanation_prompt(
            topic_name=topic_name,
            difficulty=difficulty,
            length=length,
            document_name=doc_name,
            context_text=context_text,
            page_reference=page_ref,
        )

        with st.spinner("Crafting your personalised explanation..."):
            try:
                result = generate_text(prompt=prompt, temperature=0.4, use_cache=True)
            except GeminiServiceError as exc:
                st.error(exc.message)
                return

        st.session_state["last_simple_explanation"] = {
            "topic": topic_name,
            "difficulty": difficulty,
            "length": length,
            "source": f"{doc_name} ({page_ref})" if doc_name else "General concept explanation",
            "content": result,
        }
        db.log_activity(
            activity_type="simple_explanation",
            activity_details=f"Explained '{topic_name}' ({difficulty}, {length})",
            document_id=selected_doc["id"] if (use_doc and selected_doc) else None,
        )

    last = st.session_state.get("last_simple_explanation")
    if last:
        st.divider()
        st.markdown(
            f"**{last['topic']}** • Level: `{last['difficulty']}` • Length: `{last['length']}`  \n"
            f"<small style='color:#64748B'>Source: {last['source']}</small>",
            unsafe_allow_html=True,
        )
        st.markdown(last["content"])
        st.download_button(
            "⬇️ Download Explanation (.txt)",
            data=last["content"],
            file_name=f"{last['topic'].lower().replace(' ', '_')}_explanation.txt",
            mime="text/plain",
        )
