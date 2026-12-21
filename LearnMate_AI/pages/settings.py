"""Settings page – Gemini configuration health check, preferences, and cache controls."""

from __future__ import annotations

import streamlit as st

from database import db
from services.gemini_service import (
    clear_response_cache,
    get_cache_size,
    get_configured_model,
    is_api_configured,
    list_available_models,
    reload_env,
    test_connection,
)
from utils.ui import render_hero


def render() -> None:
    render_hero(
        "Settings ⚙️",
        "Check your Google Gemini API connection, adjust learning defaults, and manage local cache.",
    )

    st.subheader("🔑 Gemini API Configuration")
    st.markdown(
        """
        <div class="lm-card-blue">
            For security, API keys are read <strong>only</strong> from environment variables (<code>.env</code>)
            and are never displayed or exposed in the frontend.
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        if is_api_configured():
            st.success("`GEMINI_API_KEY` is configured.")
        else:
            st.error("`GEMINI_API_KEY` is missing or still set to a placeholder.")
    with c2:
        st.info(f"Active `GEMINI_MODEL`: `{get_configured_model()}`")

    b1, b2, b3 = st.columns(3)
    with b1:
        if st.button("🔄 Reload `.env` File", use_container_width=True):
            reload_env()
            st.success("Reloaded environment variables from `.env`.")
            st.rerun()
    with b2:
        if st.button("🧪 Test Gemini Connection", type="primary", use_container_width=True):
            with st.spinner("Testing connection to Gemini API..."):
                ok, msg = test_connection()
            if ok:
                st.success(msg)
            else:
                st.error(msg)
    with b3:
        if st.button("🧹 Clear AI Cache", use_container_width=True):
            removed = clear_response_cache()
            st.success(f"Cleared {removed} cached response(s).")

    st.caption(f"Current in-memory response cache entries: **{get_cache_size()}**")

    with st.expander("📋 List Gemini models available to your API key"):
        if st.button("Fetch Available Models"):
            try:
                models = list_available_models()
                if models:
                    st.write(models)
                else:
                    st.info("No Gemini models were returned for this key.")
            except Exception as exc:
                st.error(str(exc))

    st.divider()
    st.subheader("🎛️ Default Learning Preferences")
    with st.form("preferences_form"):
        diff_opts = ["Beginner", "Intermediate", "Advanced"]
        len_opts = ["Short", "Medium", "Detailed"]

        cur_diff = db.get_setting("default_difficulty", "Beginner")
        cur_len = db.get_setting("default_length", "Medium")

        new_diff = st.selectbox(
            "Default explanation difficulty",
            options=diff_opts,
            index=diff_opts.index(cur_diff) if cur_diff in diff_opts else 0,
        )
        new_len = st.selectbox(
            "Default explanation length",
            options=len_opts,
            index=len_opts.index(cur_len) if cur_len in len_opts else 1,
        )
        saved = st.form_submit_button("💾 Save Preferences", type="primary")

    if saved:
        db.set_setting("default_difficulty", new_diff)
        db.set_setting("default_length", new_len)
        st.success("Preferences saved to SQLite.")

    st.divider()
    st.subheader("🗄️ Local Database Info")
    st.caption(f"SQLite file: `{db.get_db_path()}`")
    docs = db.list_documents()
    topics = db.list_topics()
    quizzes = db.list_quiz_results(limit=500)
    st.write(
        f"- Documents stored: **{len(docs)}**\n"
        f"- Topics extracted: **{len(topics)}**\n"
        f"- Quizzes saved: **{len(quizzes)}**"
    )
