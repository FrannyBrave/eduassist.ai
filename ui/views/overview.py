"""View 1: Overview & Guided Demo."""

from __future__ import annotations

import html

import streamlit as st

from eduassist.analytics import compute_operational_analytics
from eduassist.config import AppConfig
from eduassist.storage import SessionStore
from ui.styles import pill


def render_overview(
    store: SessionStore,
    config: AppConfig,
    navigate_to: callable,
) -> None:
    mode_badge = (
        pill("Live Claude API Mode (Opt-In)", "success")
        if config.is_live_allowed
        else pill("Public Demo Mode · Zero Paid API Calls", "primary")
    )
    st.markdown(
        f"""
        <div class="edu-hero">
            <div style="margin-bottom:0.55rem;">
                {mode_badge}
                {pill("Synthetic Data Only · Fictional Northstar Learning", "info")}
            </div>
            <h1>EduAssist AI: Trusted Student Support &amp; Quality Governance</h1>
            <p>
                Built for online-learning teams that need AI answers they can trust. Students get policy-grounded help,
                quality leads control scoring standards without code, personal details are masked automatically, and
                high-risk cases route to human specialists and helpdesk queues.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if config.config_warnings:
        st.warning("**Configuration Notice:** " + " ".join(config.config_warnings))

    active_rubric = store.get_active_rubric()
    kb_all = store.list_kb_articles(include_disabled=True)
    kb_active = [a for a in kb_all if a.is_enabled]
    seeded_stats = compute_operational_analytics(store, data_source_tier="seeded_demo_history")
    session_stats = compute_operational_analytics(store, data_source_tier="recorded_session")
    opps = store.list_opportunities()

    total_backlog = seeded_stats.review_backlog_count + session_stats.review_backlog_count
    kpi_items = [
        ("Active Rubric", f"v{active_rubric.version}", f"{len(active_rubric.criteria)} criteria · Pass ≥ {active_rubric.passing_threshold:.0f}"),
        ("Knowledge Base", f"{len(kb_active)}/{len(kb_all)}", "Active synthetic policy articles"),
        ("Session Inquiries", str(session_stats.inquiry_volume), "Recorded in your isolated session"),
        ("Open Review Queue", str(total_backlog), f"{session_stats.review_backlog_count} session · {seeded_stats.review_backlog_count} seeded demo"),
        ("Product Opportunities", str(len(opps)), "RICE-prioritized backlog items"),
    ]
    kpi_cards_html = "".join(
        f'<div class="edu-kpi">'
        f'<div class="edu-kpi-label">{html.escape(lbl)}</div>'
        f'<div class="edu-kpi-value">{html.escape(val)}</div>'
        f'<div class="edu-kpi-sub">{html.escape(sub)}</div>'
        f'</div>'
        for lbl, val, sub in kpi_items
    )
    st.markdown(f'<div class="edu-kpi-grid">{kpi_cards_html}</div>', unsafe_allow_html=True)

    st.markdown("### Guided Role Walkthroughs")
    st.caption("Explore all four operational roles in one private workspace. Any edits you test stay isolated to your browser session.")

    r1c1, r1c2 = st.columns(2)
    with r1c1:
        st.markdown(
            """
            <div class="edu-card">
                <div style="font-weight:700; font-size:1.02rem; margin-bottom:0.3rem;">1. Student Support Assistant</div>
                <p style="font-size:0.88rem; color:#475569; margin-bottom:0.5rem;">
                    Test 6 sample scenarios (including a frozen exam-week quiz, PDF upload help, grade dispute,
                    knowledge gap, and prompt injection) or ask your own question with automatic PII masking.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Open Student Support Assistant →", key="nav_from_ov_support", type="primary", use_container_width=True):
            navigate_to("Student Support Assistant")

        st.markdown(
            """
            <div class="edu-card" style="margin-top:0.85rem;">
                <div style="font-weight:700; font-size:1.02rem; margin-bottom:0.3rem;">3. Human Review &amp; Helpdesk Escalations</div>
                <p style="font-size:0.88rem; color:#475569; margin-bottom:0.5rem;">
                    Review escalated or failed answers alongside source policies and scores. Approve, correct, or reject
                    responses, and export signed webhook payloads to Zendesk, Salesforce, or Canvas LMS.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Open Human Review Queue →", key="nav_from_ov_review", use_container_width=True):
            navigate_to("Human Review Queue")

    with r1c2:
        st.markdown(
            """
            <div class="edu-card">
                <div style="font-weight:700; font-size:1.02rem; margin-bottom:0.3rem;">2. Rubric &amp; Workflow Studio</div>
                <p style="font-size:0.88rem; color:#475569; margin-bottom:0.5rem;">
                    Adjust scoring weights, passing thresholds, and mandatory-fail floors without editing code.
                    Publish immutable rubric versions and preview how changes affect historical scores.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Open Rubric & Workflow Studio →", key="nav_from_ov_studio", type="primary", use_container_width=True):
            navigate_to("Rubric & Workflow Studio")

        st.markdown(
            """
            <div class="edu-card" style="margin-top:0.85rem;">
                <div style="font-weight:700; font-size:1.02rem; margin-bottom:0.3rem;">4. Quality &amp; Product Intelligence</div>
                <p style="font-size:0.88rem; color:#475569; margin-bottom:0.5rem;">
                    Monitor strictly separated quality metrics, spot recurring student friction and missing help articles,
                    and turn evidence-backed issues into prioritized backlog items.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Open Quality & Product Intelligence →", key="nav_from_ov_intel", use_container_width=True):
            navigate_to("Quality & Product Intelligence")

    st.markdown("### Transparency & Responsible AI Boundaries")
    t1, t2, t3 = st.columns(3)
    with t1:
        st.markdown(
            """
            <div class="edu-card">
                <strong>Execution Provenance</strong><br/>
                <span style="font-size:0.85rem; color:#475569;">
                Every output is badged as <em>Recorded Claude Trace</em> (replayed Stage 4 evidence, $0 now), <em>Synthetic Demo Fixture</em>,
                <em>Deterministic Fallback (No AI)</em>, or <em>Live Claude API</em>. Custom questions in Public Demo Mode receive deterministic
                checks only and are marked <em>Semantic Assessment Unavailable</em> rather than scored.
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with t2:
        st.markdown(
            """
            <div class="edu-card">
                <strong>Fixed Safety Policies vs. Configurable Rules</strong><br/>
                <span style="font-size:0.85rem; color:#475569;">
                Seven safety policies (grades, deadline extensions, submission-status fabrication, account mutations,
                distress, prompt injection, other students' records) cannot be switched off via rubric weights or workflow toggles.
                Detection is pattern-based and not exhaustive; human review is the backstop.
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with t3:
        st.markdown(
            """
            <div class="edu-card">
                <strong>Synthetic Portfolio Scope</strong><br/>
                <span style="font-size:0.85rem; color:#475569;">
                All policies, tickets, and student records are fictional (<em>Northstar Online Learning</em>).
                No real student data, live LMS integrations, actual password resets, or FERPA certifications are claimed.
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )
