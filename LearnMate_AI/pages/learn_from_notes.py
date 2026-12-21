"""Module 3 & 9 – Learn From Notes (Main Feature) with genuine Human-in-the-Loop workflow."""

from __future__ import annotations

import streamlit as st

from database import db
from services.gemini_service import GeminiServiceError, is_api_configured
from services.learning_service import (
    HITL_FEEDBACK_OPTIONS,
    generate_topic_explanation,
    record_student_decision,
    revise_explanation_from_feedback,
)
from services.topic_extractor import analyze_and_save_topics
from utils.helpers import status_label
from utils.ui import navigate_to, render_badge, render_empty_state, render_hero


def render() -> None:
    render_hero(
        "Learn From Notes 🧠",
        "Select a document and topic to get a structured A–G explanation grounded in your notes — with full Human-in-the-Loop review.",
    )

    docs = db.list_documents()
    if not docs:
        render_empty_state(
            "No study notes available",
            "Upload your notes first so LearnMate AI can extract topics and explain them simply.",
        )
        if st.button("📄 Go to Upload Study Notes", type="primary"):
            navigate_to("Upload Study Notes")
        return

    doc_ids = [d["id"] for d in docs]
    default_doc_id = st.session_state.get("selected_doc_id")
    default_doc_idx = doc_ids.index(default_doc_id) if default_doc_id in doc_ids else 0

    col_doc, col_btn = st.columns([3, 1.3])
    with col_doc:
        selected_doc_id = st.selectbox(
            "1. Select Study Document",
            options=doc_ids,
            index=default_doc_idx,
            format_func=lambda i: next(d["filename"] for d in docs if d["id"] == i),
        )
    st.session_state["selected_doc_id"] = selected_doc_id
    doc = db.get_document(selected_doc_id)

    with col_btn:
        st.markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
        analyze_clicked = st.button("🔍 Analyze & Extract Topics", use_container_width=True, type="primary")

    if analyze_clicked:
        with st.spinner("Analyzing document headings and key concepts..."):
            _, source = analyze_and_save_topics(selected_doc_id, use_ai=is_api_configured())
            if source == "gemini":
                st.success("Topics extracted using Google Gemini!")
            elif source == "heuristic_fallback":
                st.warning("Gemini was unavailable; extracted topics using local heading detection.")
            else:
                st.info("Topics extracted using local heading detection (add Gemini API key for AI extraction).")

    topics = db.list_topics(document_id=selected_doc_id)

    # Allow manual custom topic addition as well
    with st.expander("➕ Add a custom topic from this document"):
        custom_topic = st.text_input("Topic name", placeholder="e.g., Supervised Learning")
        if st.button("Add Topic"):
            if custom_topic.strip():
                tid = db.upsert_topic(selected_doc_id, custom_topic.strip())
                st.session_state["selected_topic_id"] = tid
                st.success(f"Added topic '{custom_topic.strip()}'.")
                st.rerun()
            else:
                st.warning("Please enter a topic name.")

    if not topics:
        st.info("Click **Analyze & Extract Topics** above to identify key headings and concepts from your notes.")
        return

    topic_ids = [t["id"] for t in topics]
    default_topic_id = st.session_state.get("selected_topic_id")
    default_topic_idx = topic_ids.index(default_topic_id) if default_topic_id in topic_ids else 0

    selected_topic_id = st.selectbox(
        "2. Select Topic to Study",
        options=topic_ids,
        index=default_topic_idx,
        format_func=lambda i: next(
            f"{t['topic_name']}  [{status_label(t['learning_status'])}]"
            for t in topics if t["id"] == i
        ),
    )
    st.session_state["selected_topic_id"] = selected_topic_id
    topic = db.get_topic(selected_topic_id)

    if not topic or not doc:
        return

    st.markdown(
        f"""
        <div class="lm-card-purple">
            <strong>Topic:</strong> {topic['topic_name']} &nbsp;
            {render_badge(topic['learning_status'], status_label(topic['learning_status']))}
            <br><small style="color:#475569">Source: {doc['filename']} ({topic['page_reference'] or 'Document Notes'})</small>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if topic.get("summary_snippet"):
        st.caption(f"Notes overview: {topic['summary_snippet']}")

    latest_exp = db.get_latest_explanation(selected_topic_id)

    if st.button("✨ Generate Structured Explanation (A–G)", type="primary"):
        if not is_api_configured():
            st.error("Gemini API key is missing. Add `GEMINI_API_KEY` in `.env` or open **Settings**.")
        else:
            with st.spinner(f"Generating a clear A–G explanation for '{topic['topic_name']}'..."):
                try:
                    generate_topic_explanation(
                        topic_id=selected_topic_id,
                        document_name=doc["filename"],
                        document_text=doc["extracted_text"],
                        topic_name=topic["topic_name"],
                        explanation_type="structured",
                        use_cache=True,
                    )
                    st.rerun()
                except GeminiServiceError as exc:
                    st.error(exc.message)

    if not latest_exp:
        render_empty_state(
            "Ready to explain this topic",
            "Click 'Generate Structured Explanation (A–G)' above. LearnMate AI will never mark a topic "
            "as understood until you explicitly review and confirm it.",
        )
        return

    # Display current explanation
    st.markdown(
        f"""
        <div class="lm-card">
            <small style="color:#64748B">
                Explanation #{latest_exp['id']} • Type: <strong>{latest_exp['explanation_type'].title()}</strong> •
                Review status: {render_badge(latest_exp['approval_status'], status_label(latest_exp['approval_status']))} •
                Created: {latest_exp['created_at']}
            </small>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(latest_exp["content"])

    st.divider()
    st.subheader("🔄 Adapt This Explanation")

    b1, b2, b3, b4 = st.columns(4)
    adapt_action = None
    if b1.button("🔁 Explain Again", use_container_width=True):
        adapt_action = (
            "explain_again",
            "Explain the concept again from a fresh angle while keeping it accurate to the notes.",
        )
    if b2.button("🟢 Make It Simpler", use_container_width=True):
        adapt_action = (
            "simpler",
            "Rewrite using very simple beginner-friendly English, short sentences, and zero jargon.",
        )
    if b3.button("🌍 Give Another Example", use_container_width=True):
        adapt_action = (
            "another_example",
            "Keep the core facts accurate, and provide TWO brand-new, relatable real-life examples.",
        )
    if b4.button("🪜 Explain Step by Step", use_container_width=True):
        adapt_action = (
            "step_by_step",
            "Break the entire concept into small, crystal-clear numbered steps with mini checks.",
        )

    if adapt_action:
        if not is_api_configured():
            st.error("Gemini API key is required to regenerate explanations. Check Settings.")
        else:
            exp_type, instruction = adapt_action
            with st.spinner("Adapting explanation based on your request..."):
                try:
                    generate_topic_explanation(
                        topic_id=selected_topic_id,
                        document_name=doc["filename"],
                        document_text=doc["extracted_text"],
                        topic_name=topic["topic_name"],
                        mode_instruction=instruction,
                        explanation_type=exp_type,
                        use_cache=False,
                    )
                    st.rerun()
                except GeminiServiceError as exc:
                    st.error(exc.message)

    b5, b6 = st.columns(2)
    with b5:
        if st.button("✅ I Understood", use_container_width=True, type="primary"):
            st.session_state["show_understand_confirm"] = True
    with b6:
        if st.button("❓ I Still Have Doubts", use_container_width=True):
            ok, msg = record_student_decision(
                topic_id=selected_topic_id,
                topic_name=topic["topic_name"],
                decision="mark_difficult",
                feedback_type="I have not understood",
                feedback_text="Clicked 'I Still Have Doubts' while studying.",
                explanation_id=latest_exp["id"],
            )
            if ok:
                st.warning(msg)
                st.rerun()

    if st.session_state.get("show_understand_confirm"):
        st.markdown(
            """
            <div class="lm-card-blue">
                <strong>Human-in-the-Loop Confirmation Required</strong><br>
                LearnMate AI only marks a topic as <em>Understood</em> when you explicitly confirm it.
            </div>
            """,
            unsafe_allow_html=True,
        )
        confirm_check = st.checkbox(
            f"Yes, I have reviewed this explanation and I genuinely understand '{topic['topic_name']}'.",
            key=f"hitl_confirm_{selected_topic_id}",
        )
        cc1, cc2 = st.columns([1.5, 1])
        with cc1:
            if st.button("Confirm & Mark as Understood", type="primary", use_container_width=True):
                ok, msg = record_student_decision(
                    topic_id=selected_topic_id,
                    topic_name=topic["topic_name"],
                    decision="approve_understood",
                    feedback_type="I understood this topic",
                    feedback_text="Explicitly confirmed understanding.",
                    explanation_id=latest_exp["id"],
                    confirmed_understanding=confirm_check,
                )
                if ok:
                    st.session_state["show_understand_confirm"] = False
                    st.success(msg)
                    st.rerun()
                else:
                    st.warning(msg)
        with cc2:
            if st.button("Cancel", use_container_width=True):
                st.session_state["show_understand_confirm"] = False
                st.rerun()

    st.divider()
    st.subheader("🤝 Human-in-the-Loop Feedback & Review")
    st.caption(
        "Review the AI explanation, share what helped or confused you, approve it, reject it, "
        "or request a revised version tailored to your feedback."
    )

    feedback_choice = st.selectbox("Select your feedback", options=HITL_FEEDBACK_OPTIONS)
    written_feedback = st.text_area(
        "Written feedback (optional)",
        placeholder="Tell LearnMate AI which part was unclear, missing, or incorrect...",
        height=90,
    )

    f1, f2, f3 = st.columns(3)
    with f1:
        if st.button("🔄 Revise Explanation Using Feedback", use_container_width=True, type="primary"):
            if not is_api_configured():
                st.error("Gemini API key is required to revise explanations.")
            else:
                with st.spinner("Generating revised explanation from your feedback..."):
                    try:
                        revise_explanation_from_feedback(
                            topic_id=selected_topic_id,
                            document_name=doc["filename"],
                            document_text=doc["extracted_text"],
                            topic_name=topic["topic_name"],
                            previous_explanation=latest_exp["content"],
                            feedback_type=feedback_choice,
                            student_feedback_text=written_feedback,
                            previous_explanation_id=latest_exp["id"],
                        )
                        st.success("Revised explanation generated! Please review it carefully.")
                        st.rerun()
                    except GeminiServiceError as exc:
                        st.error(exc.message)
    with f2:
        if st.button("👍 Approve Explanation Quality", use_container_width=True):
            ok, msg = record_student_decision(
                topic_id=selected_topic_id,
                topic_name=topic["topic_name"],
                decision="approve_explanation_only",
                feedback_type=feedback_choice,
                feedback_text=written_feedback,
                explanation_id=latest_exp["id"],
            )
            if ok:
                st.success(msg)
                st.rerun()
    with f3:
        if st.button("⛔ Reject Explanation", use_container_width=True):
            ok, msg = record_student_decision(
                topic_id=selected_topic_id,
                topic_name=topic["topic_name"],
                decision="reject",
                feedback_type=feedback_choice,
                feedback_text=written_feedback or "Rejected during student review.",
                explanation_id=latest_exp["id"],
            )
            if ok:
                st.warning(msg)
                st.rerun()

    # Revision & feedback audit trail
    past_exps = db.list_explanations(selected_topic_id)
    past_fb = db.list_feedback(topic_id=selected_topic_id, limit=15)
    if len(past_exps) > 1 or past_fb:
        with st.expander("📜 Explanation Revision & Feedback History"):
            if past_fb:
                st.markdown("**Recorded Student Feedback**")
                for fb in past_fb:
                    st.markdown(
                        f"- {render_badge(fb['approval_status'], status_label(fb['approval_status']))} "
                        f"**{fb['feedback_type']}** — {fb['feedback_text'] or '*(no note)*'} "
                        f"<small style='color:#64748B'>({fb['created_at']})</small>",
                        unsafe_allow_html=True,
                    )
            if len(past_exps) > 1:
                st.markdown("**Previous Explanations**")
                for ex in past_exps[1:]:
                    with st.expander(f"Explanation #{ex['id']} ({ex['explanation_type']}, {ex['approval_status']})"):
                        st.markdown(ex["content"])
