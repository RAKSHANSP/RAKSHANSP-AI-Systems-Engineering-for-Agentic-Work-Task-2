"""Reusable Streamlit UI theme, CSS styling, and card components for LearnMate AI."""

from __future__ import annotations

import html
import streamlit as st


CUSTOM_CSS = """
<style>
    /* Global layout & typography */
    .main .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        max-width: 1220px;
    }

    /* Sidebar styling */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #FFFFFF 0%, #F5F3FF 100%);
        border-right: 1px solid #E2E8F0;
    }
    section[data-testid="stSidebar"] .stRadio > label {
        display: none;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] label {
        padding: 0.48rem 0.75rem;
        border-radius: 10px;
        margin-bottom: 0.2rem;
        transition: all 0.15s ease;
        border: 1px solid transparent;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
        background-color: #EFF6FF;
        border-color: #BFDBFE;
    }

    /* Brand banner */
    .lm-hero {
        background: linear-gradient(135deg, #2563EB 0%, #4F46E5 55%, #7C3AED 100%);
        color: #FFFFFF;
        padding: 1.65rem 2rem;
        border-radius: 18px;
        box-shadow: 0 10px 25px -10px rgba(37, 99, 235, 0.35);
        margin-bottom: 1.25rem;
    }
    .lm-hero h1 {
        color: #FFFFFF !important;
        margin: 0 0 0.35rem 0;
        font-size: 1.9rem;
        font-weight: 700;
        letter-spacing: -0.02em;
    }
    .lm-hero p {
        color: #E0E7FF;
        margin: 0;
        font-size: 1rem;
        line-height: 1.5;
    }

    /* Sidebar brand */
    .lm-brand {
        background: linear-gradient(135deg, #2563EB 0%, #7C3AED 100%);
        color: #FFFFFF;
        padding: 1rem 1.1rem;
        border-radius: 14px;
        margin-bottom: 1rem;
        text-align: left;
    }
    .lm-brand-title {
        font-size: 1.25rem;
        font-weight: 700;
        margin: 0;
        color: #FFFFFF;
    }
    .lm-brand-tag {
        font-size: 0.78rem;
        color: #E0E7FF;
        margin: 0.25rem 0 0 0;
        line-height: 1.35;
    }

    /* Metric / KPI cards */
    .lm-kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 4px solid #2563EB;
        border-radius: 14px;
        padding: 1rem 1.15rem;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
        margin-bottom: 0.75rem;
    }
    .lm-kpi-card.purple {
        border-top-color: #7C3AED;
    }
    .lm-kpi-card.indigo {
        border-top-color: #4F46E5;
    }
    .lm-kpi-card.amber {
        border-top-color: #D97706;
    }
    .lm-kpi-card.green {
        border-top-color: #059669;
    }
    .lm-kpi-label {
        font-size: 0.8rem;
        font-weight: 600;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        margin-bottom: 0.35rem;
    }
    .lm-kpi-value {
        font-size: 1.85rem;
        font-weight: 700;
        color: #0F172A;
        line-height: 1.1;
    }
    .lm-kpi-sub {
        font-size: 0.78rem;
        color: #64748B;
        margin-top: 0.3rem;
    }

    /* Generic rounded surface card */
    .lm-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 1.15rem 1.35rem;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.03);
        margin-bottom: 0.9rem;
    }
    .lm-card-purple {
        background: #F5F3FF;
        border: 1px solid #DDD6FE;
        border-radius: 14px;
        padding: 1rem 1.25rem;
        margin-bottom: 0.9rem;
    }
    .lm-card-blue {
        background: #EFF6FF;
        border: 1px solid #BFDBFE;
        border-radius: 14px;
        padding: 1rem 1.25rem;
        margin-bottom: 0.9rem;
    }

    /* Status badges */
    .lm-badge {
        display: inline-block;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.01em;
    }
    .lm-badge-understood { background: #DCFCE7; color: #166534; }
    .lm-badge-in_progress { background: #DBEAFE; color: #1E40AF; }
    .lm-badge-needs_revision { background: #FEF3C7; color: #92400E; }
    .lm-badge-not_started { background: #F1F5F9; color: #475569; }
    .lm-badge-approved { background: #DCFCE7; color: #166534; }
    .lm-badge-rejected { background: #FEE2E2; color: #991B1B; }
    .lm-badge-pending { background: #EDE9FE; color: #5B21B6; }

    /* Buttons */
    div.stButton > button {
        border-radius: 10px;
        font-weight: 600;
        transition: transform 0.08s ease, box-shadow 0.15s ease;
    }
    div.stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #2563EB 0%, #5B21B6 100%);
        border: none;
    }
    div.stButton > button:hover {
        transform: translateY(-1px);
    }

    /* Empty state */
    .lm-empty {
        background: linear-gradient(135deg, #EFF6FF 0%, #F5F3FF 100%);
        border: 1px dashed #93C5FD;
        border-radius: 16px;
        padding: 2rem;
        text-align: center;
        margin: 1rem 0;
    }
    .lm-empty h3 {
        color: #1E3A8A;
        margin-bottom: 0.4rem;
    }
    .lm-empty p {
        color: #475569;
        margin: 0;
    }
</style>
"""


def inject_theme() -> None:
    """Inject LearnMate AI custom CSS theme into the active Streamlit page."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_hero(title: str, subtitle: str) -> None:
    """Render a gradient page header banner."""
    st.markdown(
        f"""
        <div class="lm-hero">
            <h1>{html.escape(title)}</h1>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str | int, subtitle: str = "", accent: str = "blue") -> None:
    """Render a single KPI card."""
    accent_class = accent if accent in {"blue", "purple", "indigo", "amber", "green"} else "blue"
    sub_html = f'<div class="lm-kpi-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f"""
        <div class="lm-kpi-card {accent_class}">
            <div class="lm-kpi-label">{html.escape(label)}</div>
            <div class="lm-kpi-value">{html.escape(str(value))}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_badge(status: str, label: str | None = None) -> str:
    """Return HTML markup for a status badge pill."""
    safe_status = status if status in {
        "understood", "in_progress", "needs_revision", "not_started",
        "approved", "rejected", "pending"
    } else "not_started"
    display = label or safe_status.replace("_", " ").title()
    return f'<span class="lm-badge lm-badge-{safe_status}">{html.escape(display)}</span>'


def render_empty_state(title: str, message: str) -> None:
    """Render an informative empty state card."""
    st.markdown(
        f"""
        <div class="lm-empty">
            <h3>{html.escape(title)}</h3>
            <p>{html.escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def navigate_to(page_name: str) -> None:
    """Switch active page in session state and rerun."""
    st.session_state["current_page"] = page_name
    st.rerun()
