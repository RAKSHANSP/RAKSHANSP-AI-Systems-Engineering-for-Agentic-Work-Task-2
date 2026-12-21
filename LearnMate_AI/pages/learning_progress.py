"""Module 10 – My Learning Progress & Analytics page."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from database import db
from utils.helpers import status_label
from utils.ui import navigate_to, render_badge, render_empty_state, render_hero, render_kpi_card


def render() -> None:
    render_hero(
        "My Learning Progress 📊",
        "Track documents, studied and human-approved topics, quiz performance, feedback, and study history.",
    )

    try:
        metrics = db.get_dashboard_metrics()
        docs = db.list_documents()
        topics = db.list_topics()
        quizzes = db.list_quiz_results(limit=100)
        feedback_rows = db.list_feedback(limit=100)
        history_rows = db.list_learning_history(limit=150)
    except db.DatabaseError as exc:
        st.error(f"Could not load progress records: {exc}")
        return

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Documents", metrics["total_documents"], "Stored in SQLite", accent="blue")
    with k2:
        render_kpi_card("Understood", metrics["topics_understood"], "Human-approved", accent="green")
    with k3:
        render_kpi_card("Needs Revision", metrics["topics_revision"], "Marked difficult", accent="amber")
    with k4:
        avg_str = f"{metrics['average_quiz_score']:.1f}%" if metrics["quizzes_completed"] > 0 else "—"
        render_kpi_card("Avg Quiz Score", avg_str, f"{metrics['quizzes_completed']} quiz(zes)", accent="purple")

    if not docs and not history_rows:
        render_empty_state(
            "No learning history yet",
            "Start by uploading notes, studying topics, confirming understanding, and taking quizzes.",
        )
        return

    st.markdown("")
    c1, c2 = st.columns(2)

    with c1:
        st.subheader("📈 Quiz Performance")
        if quizzes:
            df_q = pd.DataFrame(quizzes).sort_values("id")
            df_q["attempt"] = [f"#{i}" for i in range(1, len(df_q) + 1)]
            fig_q = px.line(
                df_q,
                x="attempt",
                y="score",
                markers=True,
                hover_data=["topic_name", "difficulty", "question_type"],
                color_discrete_sequence=["#2563EB"],
            )
            fig_q.update_layout(
                height=300,
                yaxis_range=[0, 105],
                xaxis_title="Quiz Attempt",
                yaxis_title="Score (%)",
                margin=dict(l=10, r=10, t=20, b=10),
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
            )
            st.plotly_chart(fig_q, use_container_width=True)
        else:
            st.info("Take a quiz in **Quiz Generator** to see your score trend.")

    with c2:
        st.subheader("🥧 Topic Completion Breakdown")
        if topics:
            counts = {
                "Understood": sum(1 for t in topics if t["learning_status"] == "understood"),
                "In Progress": sum(1 for t in topics if t["learning_status"] == "in_progress"),
                "Needs Revision": sum(1 for t in topics if t["learning_status"] == "needs_revision"),
                "Not Started": sum(1 for t in topics if t["learning_status"] == "not_started"),
            }
            df_t = pd.DataFrame({"Status": list(counts.keys()), "Count": list(counts.values())})
            df_t = df_t[df_t["Count"] > 0]
            fig_t = px.pie(
                df_t,
                names="Status",
                values="Count",
                hole=0.45,
                color="Status",
                color_discrete_map={
                    "Understood": "#059669",
                    "In Progress": "#2563EB",
                    "Needs Revision": "#D97706",
                    "Not Started": "#94A3B8",
                },
            )
            fig_t.update_layout(height=300, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_t, use_container_width=True)
        else:
            st.info("Extract topics in **Learn From Notes** to track completion.")

    st.subheader("🗓️ Learning Activity Over Time")
    if history_rows:
        df_h = pd.DataFrame(history_rows)
        df_h["date"] = df_h["created_at"].str.slice(0, 10)
        daily = df_h.groupby("date").size().reset_index(name="Actions")
        fig_h = px.bar(daily, x="date", y="Actions", color_discrete_sequence=["#7C3AED"])
        fig_h.update_layout(
            height=260,
            margin=dict(l=10, r=10, t=10, b=10),
            xaxis_title="Date",
            yaxis_title="Recorded Actions",
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_h, use_container_width=True)

    tab_topics, tab_quiz, tab_fb, tab_hist = st.tabs(
        ["Topics & Revision", "Quiz History", "HITL Feedback Log", "Activity History"]
    )

    with tab_topics:
        if not topics:
            st.info("No topics extracted yet.")
        else:
            filter_status = st.selectbox(
                "Filter topics by status",
                options=["All", "Needs Revision / Difficult", "Understood", "In Progress", "Not Started"],
            )
            filtered = topics
            if filter_status == "Needs Revision / Difficult":
                filtered = [t for t in topics if t["learning_status"] == "needs_revision" or t["is_difficult"]]
            elif filter_status == "Understood":
                filtered = [t for t in topics if t["learning_status"] == "understood"]
            elif filter_status == "In Progress":
                filtered = [t for t in topics if t["learning_status"] == "in_progress"]
            elif filter_status == "Not Started":
                filtered = [t for t in topics if t["learning_status"] == "not_started"]

            if not filtered:
                st.info("No topics match this filter.")
            else:
                for t in filtered:
                    c_info, c_btn = st.columns([4, 1])
                    with c_info:
                        st.markdown(
                            f"**{t['topic_name']}** ({t['filename']}) &nbsp; "
                            f"{render_badge(t['learning_status'], status_label(t['learning_status']))}",
                            unsafe_allow_html=True,
                        )
                    with c_btn:
                        if st.button("Revisit Topic", key=f"prog_rev_{t['id']}", use_container_width=True):
                            st.session_state["selected_doc_id"] = t["document_id"]
                            st.session_state["selected_topic_id"] = t["id"]
                            navigate_to("Learn From Notes")

    with tab_quiz:
        if not quizzes:
            st.info("No quizzes completed yet.")
        else:
            df_quiz_tbl = pd.DataFrame(
                [
                    {
                        "Date": q["created_at"],
                        "Document": q.get("filename") or "Deleted",
                        "Topic": q.get("topic_name") or "All topics",
                        "Type": q["question_type"],
                        "Difficulty": q["difficulty"],
                        "Score": f"{q['score']:.1f}%",
                        "Result": f"{q['correct_answers']}/{q['total_questions']}",
                    }
                    for q in quizzes
                ]
            )
            st.dataframe(df_quiz_tbl, use_container_width=True, hide_index=True)

    with tab_fb:
        if not feedback_rows:
            st.info("No Human-in-the-Loop feedback recorded yet.")
        else:
            df_fb = pd.DataFrame(
                [
                    {
                        "Date": f["created_at"],
                        "Topic": f["topic_name"],
                        "Document": f["filename"],
                        "Feedback": f["feedback_type"],
                        "Approval": status_label(f["approval_status"]),
                        "Comment": f["feedback_text"],
                    }
                    for f in feedback_rows
                ]
            )
            st.dataframe(df_fb, use_container_width=True, hide_index=True)

    with tab_hist:
        if not history_rows:
            st.info("No activity recorded yet.")
        else:
            df_act = pd.DataFrame(
                [
                    {
                        "Time": h["created_at"],
                        "Activity": h["activity_type"].replace("_", " ").title(),
                        "Details": h["activity_details"],
                        "Document": h.get("filename") or "—",
                        "Topic": h.get("topic_name") or "—",
                    }
                    for h in history_rows
                ]
            )
            st.dataframe(df_act, use_container_width=True, hide_index=True)
