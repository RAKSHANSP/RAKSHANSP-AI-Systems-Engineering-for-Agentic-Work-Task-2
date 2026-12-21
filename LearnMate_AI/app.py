"""LearnMate AI – A Human-in-the-Loop Intelligent Learning Assistant.

Main Streamlit entry point and sidebar router.
Run with: streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from database import db
from pages import (
    ask_doubts,
    dashboard,
    learn_from_notes,
    learning_progress,
    quiz_generator,
    real_life_examples,
    settings,
    simple_explanation,
    summarizer,
    upload_notes,
)
from services.gemini_service import get_configured_model, is_api_configured
from utils.ui import inject_theme

PAGE_REGISTRY = {
    "Dashboard": ("🏠", dashboard.render),
    "Upload Study Notes": ("📄", upload_notes.render),
    "Learn From Notes": ("🧠", learn_from_notes.render),
    "Ask AI Doubts": ("💬", ask_doubts.render),
    "Simple Explanation": ("✨", simple_explanation.render),
    "Real-Life Examples": ("🌍", real_life_examples.render),
    "Smart Summarizer": ("📝", summarizer.render),
    "Quiz Generator": ("✅", quiz_generator.render),
    "My Learning Progress": ("📊", learning_progress.render),
    "Settings": ("⚙️", settings.render),
}


def _init_app() -> None:
    st.set_page_config(
        page_title="LearnMate AI",
        page_icon="🎓",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_theme()
    try:
        db.init_db()
    except db.DatabaseError as exc:
        st.error(f"Database initialization error: {exc}")
        st.stop()

    if "current_page" not in st.session_state or st.session_state["current_page"] not in PAGE_REGISTRY:
        st.session_state["current_page"] = "Dashboard"


def _render_sidebar() -> str:
    page_names = list(PAGE_REGISTRY.keys())
    with st.sidebar:
        st.markdown(
            """
            <div class="lm-brand">
                <p class="lm-brand-title">🎓 LearnMate AI</p>
                <p class="lm-brand-tag">Understand Better. Learn Smarter. Remember Longer.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.caption("NAVIGATION")
        current_idx = page_names.index(st.session_state["current_page"])
        selected = st.radio(
            "Navigate",
            options=page_names,
            index=current_idx,
            format_func=lambda name: f"{PAGE_REGISTRY[name][0]}  {name}",
            label_visibility="collapsed",
        )
        if selected != st.session_state["current_page"]:
            st.session_state["current_page"] = selected
            st.rerun()

        st.divider()
        if is_api_configured():
            st.success(f"Gemini Connected\n\nModel: `{get_configured_model()}`", icon="🟢")
        else:
            st.warning("Gemini API key missing.\nConfigure `.env` or open **Settings**.", icon="🟡")

        try:
            doc_count = len(db.list_documents())
        except db.DatabaseError:
            doc_count = 0
        st.caption(f"📚 Uploaded documents: **{doc_count}**")

    return st.session_state["current_page"]


def main() -> None:
    _init_app()
    active_page = _render_sidebar()
    _, render_fn = PAGE_REGISTRY[active_page]
    try:
        render_fn()
    except Exception as exc:
        st.error(
            "An unexpected issue occurred while loading this page. "
            "Please refresh the app or check your configuration in Settings."
        )
        with st.expander("Technical details (for debugging)"):
            st.code(str(exc))


if __name__ == "__main__":
    main()
