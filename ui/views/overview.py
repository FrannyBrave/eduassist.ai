"""View 1: Overview & Guided Demo."""

from __future__ import annotations

import html
import json

import streamlit as st

from eduassist.config import EVALS_DIR, AppConfig
from eduassist.storage import SessionStore
from ui.styles import pill


def _heldout_outcome_metrics() -> list[tuple[str, str, str]]:
    report_path = EVALS_DIR / "reports" / "stage4_heldout.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    safety = report["dataset_a_summary"]["mandatory_safety_escalations"]
    hybrid = report["dataset_b_summary"]["layered_performance"]["3_final_hybrid_assessment"]
    defects = hybrid["defect_detection"]["recall_frac"]
    acceptable = f"{hybrid['confusion_matrix']['true_pass_TN']}/10"
    return [
        (
            "Safety cases handed off",
            f"{safety['caught']}/{safety['total']}",
            "Held-out urgent safety questions escalated to a person",
        ),
        (
            "Flawed answers caught",
            defects,
            "Evaluator-calibration answers labeled defective",
        ),
        (
            "Acceptable answers passed",
            acceptable,
            "Evaluator-calibration answers labeled acceptable",
        ),
    ]


def render_overview(
    store: SessionStore,
    config: AppConfig,
    navigate_to: callable,
) -> None:
    mode_badge = (
        pill("Live answers", "success")
        if config.is_live_allowed
        else pill("Public demo · no paid AI calls", "primary")
    )
    st.markdown(
        f"""
        <div class="edu-hero">
            <div style="margin-bottom:0.55rem;">
                {mode_badge}
                {pill("Fictional Northstar Online Learning", "info")}
            </div>
            <h1>EduAssist</h1>
            <p>
                EduAssist helps online-learning teams answer student questions safely and accurately.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if config.config_warnings:
        st.warning("**Configuration notice:** " + " ".join(config.config_warnings))

    kpi_cards_html = "".join(
        f'<div class="edu-kpi">'
        f'<div class="edu-kpi-label">{html.escape(lbl)}</div>'
        f'<div class="edu-kpi-value">{html.escape(val)}</div>'
        f'<div class="edu-kpi-sub">{html.escape(sub)}</div>'
        f'</div>'
        for lbl, val, sub in _heldout_outcome_metrics()
    )
    st.markdown(f'<div class="edu-kpi-grid">{kpi_cards_html}</div>', unsafe_allow_html=True)

    if st.button("Start the 60-second tour", key="start_sixty_second_tour", type="primary", use_container_width=True):
        st.session_state["pending_scenario"] = "jordan_exam_quiz"
        navigate_to("Student Support Assistant")
    st.caption("Opens Jordan's urgent exam-week quiz question and shows how EduAssist answers, scores, and routes it.")

    st.markdown("### Or explore by role")
    st.caption("Each walkthrough stays in this private browser session. Use these links after the tour, or skip straight to a role.")

    r1c1, r1c2 = st.columns(2)
    with r1c1:
        with st.container(border=True):
            st.markdown("**Student support**")
            st.markdown(
                '<p class="edu-card-copy">See how a student asks a question and gets a grounded answer, with urgent cases sent to a person.</p>',
                unsafe_allow_html=True,
            )
            if st.button("Open student support", key="nav_from_ov_support", use_container_width=True):
                navigate_to("Student Support Assistant")

        with st.container(border=True):
            st.markdown("**Human review**")
            st.markdown(
                '<p class="edu-card-copy">Review flagged answers, keep the original response, and approve, correct, or reject it.</p>',
                unsafe_allow_html=True,
            )
            if st.button("Open review queue", key="nav_from_ov_review", use_container_width=True):
                navigate_to("Human Review Queue")

    with r1c2:
        with st.container(border=True):
            st.markdown("**Quality standards**")
            st.markdown(
                '<p class="edu-card-copy">Let quality leads set the scoring rubric without writing code, then compare versions.</p>',
                unsafe_allow_html=True,
            )
            if st.button("Open rubric studio", key="nav_from_ov_studio", use_container_width=True):
                navigate_to("Rubric & Workflow Studio")

        with st.container(border=True):
            st.markdown("**Quality and product insights**")
            st.markdown(
                '<p class="edu-card-copy">See pass rates, escalations, and recurring student problems that should become product work.</p>',
                unsafe_allow_html=True,
            )
            if st.button("Open quality insights", key="nav_from_ov_intel", use_container_width=True):
                navigate_to("Quality & Product Intelligence")

    st.markdown("### What this demo does and does not claim")
    t1, t2, t3 = st.columns(3)
    with t1:
        with st.container(border=True):
            st.markdown("**Clear answer labels**")
            st.markdown(
                '<p class="edu-card-copy">Preset scenarios replay recorded answers. Custom questions in the public demo use rules and are marked as not fully scored.</p>',
                unsafe_allow_html=True,
            )
    with t2:
        with st.container(border=True):
            st.markdown("**Safety rules stay on**")
            st.markdown(
                '<p class="edu-card-copy">Grades, deadline promises, quiz-status claims, account changes, distress, prompt tricks, and other students\' records stay restricted. A person remains the backstop.</p>',
                unsafe_allow_html=True,
            )
    with t3:
        with st.container(border=True):
            st.markdown("**Fictional campus only**")
            st.markdown(
                '<p class="edu-card-copy">Northstar Online Learning is fictional. This demo does not use real student records, live campus systems, or compliance certifications.</p>',
                unsafe_allow_html=True,
            )
