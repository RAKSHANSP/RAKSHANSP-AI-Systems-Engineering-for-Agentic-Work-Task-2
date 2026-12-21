"""Module 4 – Ask AI Doubts chat interface grounded in uploaded notes."""

from __future__ import annotations

import streamlit as st

from database import db
from prompts.prompt_templates import build_doubt_solving_prompt
from services.context_retriever import retrieve_relevant_context
from services.gemini_service import GeminiServiceError, generate_text, is_api_configured
from utils.ui import navigate_to, render_empty_state, render_hero


def render() -> None:
    render_hero(
        "Ask AI Doubts 💬",
        "Ask questions about your uploaded notes. Answers stay grounded in your document and include source references.",
    )

    docs = db.list_documents()
    if not docs:
        render_empty_state(
            "No study notes uploaded",
            "Upload your lecture notes first so LearnMate AI can answer your doubts using your actual material.",
        )
        if st.button("📄 Upload Study Notes", type="primary"):
            navigate_to("Upload Study Notes")
        return

    doc_ids = [d["id"] for d in docs]
    default_doc_id = st.session_state.get("selected_doc_id")
    default_idx = doc_ids.index(default_doc_id) if default_doc_id in doc_ids else 0

    top_c1, top_c2 = st.columns([3, 1])
    with top_c1:
        selected_doc_id = st.selectbox(
            "Active Study Document",
            options=doc_ids,
            index=default_idx,
            format_func=lambda i: next(d["filename"] for d in docs if d["id"] == i),
        )
    st.session_state["selected_doc_id"] = selected_doc_id
    doc = db.get_document(selected_doc_id)

    chat_key = f"doubt_chat_{selected_doc_id}"
    if chat_key not in st.session_state:
        st.session_state[chat_key] = []

    with top_c2:
        st.markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
        if st.button("🧹 Clear Chat", use_container_width=True):
            st.session_state[chat_key] = []
            st.rerun()

    st.caption(
        "Grounding guarantee: If your question isn't clearly covered in the uploaded notes, "
        "LearnMate AI will tell you honestly instead of guessing."
    )

    if not st.session_state[chat_key]:
        st.markdown(
            """
            <div class="lm-card-blue">
                <strong>Try asking:</strong>
                <ul>
                    <li>What is the main concept explained in this document?</li>
                    <li>Can you give a simple example of the first key definition?</li>
                    <li>How are two concepts in these notes different?</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    for msg in st.session_state[chat_key]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("reference"):
                st.caption(f"📖 Reference: {msg['reference']} in `{doc['filename']}`")

    question = st.chat_input("Ask a doubt from your uploaded notes...")
    if question:
        if not is_api_configured():
            st.error("Gemini API key is not configured. Please add `GEMINI_API_KEY` in `.env` or open Settings.")
            return

        st.session_state[chat_key].append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            with st.spinner("Searching your notes and preparing an answer..."):
                context_text, page_ref = retrieve_relevant_context(
                    doc["extracted_text"],
                    question,
                    max_chars=8500,
                    top_k=5,
                )
                prompt = build_doubt_solving_prompt(
                    document_name=doc["filename"],
                    question=question,
                    context_text=context_text,
                    page_reference=page_ref,
                    conversation_history=st.session_state[chat_key][:-1],
                )
                try:
                    answer = generate_text(prompt=prompt, temperature=0.25, use_cache=False)
                except GeminiServiceError as exc:
                    st.error(exc.message)
                    st.session_state[chat_key].pop()
                    return

                st.markdown(answer)
                st.caption(f"📖 Reference: {page_ref} in `{doc['filename']}`")
                st.session_state[chat_key].append(
                    {"role": "assistant", "content": answer, "reference": page_ref}
                )
                db.log_activity(
                    activity_type="doubt_asked",
                    activity_details=f"Asked doubt on '{doc['filename']}': {question[:80]}",
                    document_id=selected_doc_id,
                )
