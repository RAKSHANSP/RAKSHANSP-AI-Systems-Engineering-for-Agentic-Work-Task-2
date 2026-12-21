"""Module 1 – Dashboard page displaying real SQLite learning statistics."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from database import db
from utils.helpers import status_label
from utils.ui import navigate_to, render_badge, render_empty_state, render_hero, render_kpi_card


def render() -> None:
    render_hero(
        "Welcome back to LearnMate AI 👋",
        "Your personalised, document-grounded study companion with Human-in-the-Loop understanding checks.",
    )

    # Quick-access buttons
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        if st.button("📄 Upload Notes", use_container_width=True, type="primary"):
            navigate_to("Upload Study Notes")
    with c2:
        if st.button("🧠 Start Learning", use_container_width=True):
            navigate_to("Learn From Notes")
    with c3:
        if st.button("💬 Ask a Doubt", use_container_width=True):
            navigate_to("Ask AI Doubts")
    with c4:
        if st.button("✅ Generate Quiz", use_container_width=True):
            navigate_to("Quiz Generator")

    st.markdown("")

    try:
        metrics = db.get_dashboard_metrics()
        history = db.list_learning_history(limit=200)
        topics = db.list_topics()
    except db.DatabaseError as exc:
        st.error(f"Could not load dashboard metrics: {exc}")
        return

    # KPI Row — strictly real data from SQLite
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card(
            "Uploaded Docs",
            metrics["total_documents"],
            "PDF, DOCX & TXT",
            accent="blue",
        )
    with k2:
        render_kpi_card(
            "Topics Studied",
            metrics["topics_studied"],
            f"of {metrics['topics_total']} extracted",
            accent="indigo",
        )
    with k3:
        render_kpi_card(
            "Quizzes Done",
            metrics["quizzes_completed"],
            "Saved in SQLite",
            accent="purple",
        )
    with k4:
        avg_display = f"{metrics['average_quiz_score']:.1f}%" if metrics["quizzes_completed"] > 0 else "—"
        render_kpi_card(
            "Avg Quiz Score",
            avg_display,
            "Across all attempts",
            accent="green",
        )
    with k5:
        render_kpi_card(
            "Needs Revision",
            metrics["topics_revision"],
            "Marked difficult",
            accent="amber",
        )

    if metrics["total_documents"] == 0:
        render_empty_state(
            "No study notes uploaded yet",
            "Upload your first PDF, DOCX, or TXT lecture notes to unlock AI explanations, "
            "doubt solving, smart summaries, quizzes, and real progress tracking.",
        )
        if st.button("📤 Upload Your First Study Notes", type="primary"):
            navigate_to("Upload Study Notes")
        return

    st.markdown("")
    left_col, right_col = st.columns([1.25, 1])

    with left_col:
        st.subheader("📈 Learning Progress Chart")
        if topics:
            status_counts = {
                "Understood": sum(1 for t in topics if t["learning_status"] == "understood"),
                "In Progress": sum(1 for t in topics if t["learning_status"] == "in_progress"),
                "Needs Revision": sum(1 for t in topics if t["learning_status"] == "needs_revision"),
                "Not Started": sum(1 for t in topics if t["learning_status"] == "not_started"),
            }
            df_status = pd.DataFrame(
                {"Status": list(status_counts.keys()), "Topics": list(status_counts.values())}
            )
            fig = px.bar(
                df_status,
                x="Status",
                y="Topics",
                color="Status",
                color_discrete_map={
                    "Understood": "#059669",
                    "In Progress": "#2563EB",
                    "Needs Revision": "#D97706",
                    "Not Started": "#94A3B8",
                },
                text="Topics",
            )
            fig.update_layout(
                height=310,
                showlegend=False,
                margin=dict(l=10, r=10, t=20, b=10),
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
            )
            fig.update_traces(textposition="outside")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Analyze an uploaded document in **Learn From Notes** to populate topic progress.")

    with right_col:
        st.subheader("🗓️ Activity Over Time")
        if history:
            df_hist = pd.DataFrame(history)
            df_hist["date"] = df_hist["created_at"].str.slice(0, 10)
            daily = df_hist.groupby("date").size().reset_index(name="Activities")
            fig_act = px.area(
                daily,
                x="date",
                y="Activities",
                markers=True,
                color_discrete_sequence=["#7C3AED"],
            )
            fig_act.update_layout(
                height=310,
                margin=dict(l=10, r=10, t=20, b=10),
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
                xaxis_title="Date",
                yaxis_title="Study Actions",
            )
            st.plotly_chart(fig_act, use_container_width=True)
        else:
            st.info("Your daily study actions will appear here as you learn.")

    st.markdown("")
    col_diff, col_recent = st.columns(2)

    with col_diff:
        st.subheader("🚩 Topics Marked as Difficult")
        difficult = metrics["difficult_topics"]
        if not difficult:
            st.info("Great job! No topics are currently flagged as difficult.")
        else:
            for item in difficult:
                r1, r2 = st.columns([3, 1])
                with r1:
                    st.markdown(
                        f"**{item['topic_name']}**  \n"
                        f"<small style='color:#64748B'>{item['filename']} • {render_badge(item['learning_status'], status_label(item['learning_status']))}</small>",
                        unsafe_allow_html=True,
                    )
                with r2:
                    if st.button("Revisit", key=f"dash_rev_{item['id']}", use_container_width=True):
                        st.session_state["selected_doc_id"] = item["document_id"]
                        st.session_state["selected_topic_id"] = item["id"]
                        navigate_to("Learn From Notes")

    with col_recent:
        st.subheader("🕘 Recently Studied Topics")
        recent = metrics["recent_topics"]
        if not recent:
            st.info("No topics studied yet. Open **Learn From Notes** to start studying.")
        else:
            for item in recent:
                r1, r2 = st.columns([3, 1])
                with r1:
                    when = (item.get("last_studied_at") or "")[:16]
                    st.markdown(
                        f"**{item['topic_name']}**  \n"
                        f"<small style='color:#64748B'>{item['filename']} • {when} • {render_badge(item['learning_status'], status_label(item['learning_status']))}</small>",
                        unsafe_allow_html=True,
                    )
                with r2:
                    if st.button("Open", key=f"dash_open_{item['id']}", use_container_width=True):
                        st.session_state["selected_doc_id"] = item["document_id"]
                        st.session_state["selected_topic_id"] = item["id"]
                        navigate_to("Learn From Notes")
