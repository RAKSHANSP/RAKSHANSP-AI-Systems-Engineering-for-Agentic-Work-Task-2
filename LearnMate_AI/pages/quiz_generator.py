"""Module 8 – Quiz Generator & Evaluation page."""

from __future__ import annotations

import streamlit as st

from database import db
from services.gemini_service import GeminiServiceError, is_api_configured
from services.quiz_service import evaluate_quiz_answers, generate_quiz, save_quiz_attempt
from utils.ui import navigate_to, render_empty_state, render_hero, render_kpi_card


def render() -> None:
    render_hero(
        "Quiz Generator ✅",
        "Test your understanding with MCQs, True/False, or Short-Answer questions strictly grounded in your notes.",
    )

    docs = db.list_documents()
    if not docs:
        render_empty_state(
            "No study notes available",
            "Upload your study notes first so LearnMate AI can generate quizzes based on your material.",
        )
        if st.button("📄 Go to Upload Study Notes", type="primary"):
            navigate_to("Upload Study Notes")
        return

    doc_ids = [d["id"] for d in docs]
    default_doc_id = st.session_state.get("selected_doc_id")
    default_idx = doc_ids.index(default_doc_id) if default_doc_id in doc_ids else 0

    selected_doc_id = st.selectbox(
        "1. Select Study Document",
        options=doc_ids,
        index=default_idx,
        format_func=lambda i: next(d["filename"] for d in docs if d["id"] == i),
    )
    st.session_state["selected_doc_id"] = selected_doc_id
    doc = db.get_document(selected_doc_id)
    topics = db.list_topics(document_id=selected_doc_id)

    topic_map: dict[str, int | None] = {"All topics in document": None}
    for t in topics:
        topic_map[t["topic_name"]] = t["id"]

    c1, c2, c3, c4 = st.columns([2, 1, 1.2, 1.6])
    with c1:
        selected_topic_label = st.selectbox("2. Topic", options=list(topic_map.keys()))
    with c2:
        num_questions = st.number_input("Questions", min_value=2, max_value=15, value=5, step=1)
    with c3:
        difficulty = st.selectbox("Difficulty", options=["Beginner", "Intermediate", "Advanced"], index=1)
    with c4:
        question_type = st.selectbox(
            "Question Type",
            options=["Multiple-choice questions", "True or False", "Short-answer questions"],
        )

    if st.button("🎯 Generate Quiz", type="primary"):
        if not is_api_configured():
            st.error("Gemini API key is missing. Add `GEMINI_API_KEY` in `.env` or open Settings.")
            return

        with st.spinner("Generating and validating quiz questions from your notes..."):
            try:
                questions, page_ref = generate_quiz(
                    document_name=doc["filename"],
                    document_text=doc["extracted_text"],
                    topic_name=selected_topic_label,
                    num_questions=int(num_questions),
                    difficulty=difficulty,
                    question_type=question_type,
                )
            except GeminiServiceError as exc:
                st.error(exc.message)
                return

        st.session_state["active_quiz"] = {
            "document_id": selected_doc_id,
            "document_name": doc["filename"],
            "topic_id": topic_map[selected_topic_label],
            "topic_name": selected_topic_label,
            "difficulty": difficulty,
            "question_type": question_type,
            "page_ref": page_ref,
            "questions": questions,
            "submitted": False,
            "evaluation": None,
        }
        st.rerun()

    quiz = st.session_state.get("active_quiz")
    if not quiz:
        return

    st.divider()
    st.markdown(
        f"### Quiz: {quiz['topic_name']}  \n"
        f"<small style='color:#64748B'>{quiz['document_name']} • {quiz['page_ref']} • "
        f"{quiz['difficulty']} • {quiz['question_type']}</small>",
        unsafe_allow_html=True,
    )

    if not quiz["submitted"]:
        st.info("Answers are hidden until you submit the quiz.")
        with st.form("quiz_submission_form"):
            user_answers: dict[int, str] = {}
            is_short = "short" in quiz["question_type"].lower()
            for q in quiz["questions"]:
                st.markdown(f"**Q{q['id']}. {q['question']}**")
                if is_short:
                    user_answers[q["id"]] = st.text_area(
                        f"Your answer for Q{q['id']}",
                        key=f"quiz_ans_{q['id']}",
                        height=75,
                        label_visibility="collapsed",
                        placeholder="Type your answer in 1–3 sentences...",
                    )
                else:
                    choice = st.radio(
                        f"Options for Q{q['id']}",
                        options=q["options"],
                        index=None,
                        key=f"quiz_ans_{q['id']}",
                        label_visibility="collapsed",
                    )
                    user_answers[q["id"]] = choice or ""
                st.markdown("")

            submitted = st.form_submit_button("✅ Submit Quiz & Evaluate", type="primary")

        if submitted:
            evaluation = evaluate_quiz_answers(
                questions=quiz["questions"],
                user_answers=user_answers,
                question_type=quiz["question_type"],
            )
            save_quiz_attempt(
                topic_id=quiz["topic_id"],
                document_id=quiz["document_id"],
                difficulty=quiz["difficulty"],
                question_type=quiz["question_type"],
                evaluation=evaluation,
            )
            quiz["submitted"] = True
            quiz["evaluation"] = evaluation
            st.session_state["active_quiz"] = quiz
            st.rerun()

    else:
        ev = quiz["evaluation"]
        m1, m2, m3 = st.columns(3)
        with m1:
            render_kpi_card("Score", f"{ev['score']:.1f}%", "Saved to SQLite", accent="green" if ev["score"] >= 70 else "amber")
        with m2:
            render_kpi_card("Correct", f"{ev['correct_answers']} / {ev['total_questions']}", quiz["question_type"], accent="blue")
        with m3:
            render_kpi_card("Weak Concepts", len(ev["weak_topics"]), "Flagged for revision", accent="purple")

        if ev["weak_topics"]:
            st.warning("Weak areas to revisit: **" + "**, **".join(ev["weak_topics"]) + "**")
            if quiz["score"] < 60 and quiz["topic_id"] is not None:
                st.info("Because this score was below 60%, this topic has been flagged as **Needs Revision** on your dashboard.")
        else:
            st.success("Excellent work! Remember to confirm your understanding in **Learn From Notes** if you haven't yet.")

        st.subheader("📝 Answer Review & Explanations")
        for item in ev["details"]:
            icon = "✅" if item["is_correct"] else "❌"
            with st.expander(f"{icon} Q{item['id']}: {item['question']}", expanded=not item["is_correct"]):
                st.markdown(f"**Your answer:** {item['user_answer']}")
                st.markdown(f"**Correct answer:** {item['correct_answer']}")
                if item.get("explanation"):
                    st.markdown(f"**Explanation:** {item['explanation']}")
                if item.get("page_reference"):
                    st.caption(f"Source reference: {item['page_reference']}")

        if st.button("🔁 Take Another Quiz"):
            st.session_state.pop("active_quiz", None)
            st.rerun()
