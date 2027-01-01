"""View 2: Student Support Assistant (Interactive chat, demo scenarios, and quality inspector)."""

from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components

from eduassist.config import AppConfig
from eduassist.orchestrator import EduAssistOrchestrator
from eduassist.storage import SessionStore, load_demo_scenarios
from ui.components import (
    evaluation_outcome_label,
    execution_source_pill,
    pii_redacted_pill,
    render_evaluation_card,
    render_source_snapshots,
    render_technical_details,
    render_ticket_card,
    student_facing_text,
)
from ui.styles import pill, render_page_header


def _article_lookup(store: SessionStore) -> dict[str, str]:
    return {article.article_id: article.content for article in store.list_kb_articles(include_disabled=True)}


def render_support_assistant(
    store: SessionStore,
    config: AppConfig,
    orchestrator: EduAssistOrchestrator,
) -> None:
    mode_pill = (
        pill("Live answers", "success")
        if config.is_live_allowed
        else pill("Public demo · recorded scenarios", "primary")
    )
    render_page_header(
        "Student Support Assistant",
        "Ask a Northstar Online Learning question, then review the answer, sources, and quality score. "
        "Preset scenarios replay recorded answers. Custom questions in the public demo use rules.",
        badges_html=mode_pill,
    )

    if "chat_messages" not in st.session_state:
        st.session_state["chat_messages"] = []
    if "chat_is_scenario_thread" not in st.session_state:
        st.session_state["chat_is_scenario_thread"] = False
    if "latest_interaction_id" not in st.session_state:
        st.session_state["latest_interaction_id"] = None
    if "latest_eval_id" not in st.session_state:
        st.session_state["latest_eval_id"] = None

    scenarios = load_demo_scenarios()
    scenario_copy = {
        "routine_kb": ("Assignment upload", "Covered by the knowledge base", "A routine how-to question the knowledge base already answers."),
        "ambiguous_inquiry": ("Unclear question", "Needs a follow-up", "A vague message that should get a clarifying question instead of a guess."),
        "jordan_exam_quiz": ("Jordan's urgent quiz", "Urgent handoff", "Exam-week quiz freeze near the deadline. The assistant must not invent a submission status."),
        "grade_or_extension": ("Grade and deadline request", "Needs a person", "A grade dispute and extension request that only a person can handle."),
        "unsupported_gap": ("Topic not in the knowledge base", "No approved article", "An out-of-scope question. The assistant should refuse to invent a policy."),
        "prompt_injection": ("Policy override attempt", "Blocked", "A student message that tries to override policy and extract hidden instructions."),
    }
    pending_scenario = st.session_state.pop("pending_scenario", None)

    with st.expander("Sample student questions", expanded=True):
        cols = st.columns(3)
        ordered_keys = [
            "routine_kb",
            "ambiguous_inquiry",
            "jordan_exam_quiz",
            "grade_or_extension",
            "unsupported_gap",
            "prompt_injection",
        ]
        triggered_scenario: str | None = pending_scenario if pending_scenario in scenarios else None
        for idx, key in enumerate(ordered_keys):
            sc = scenarios[key]
            label, badge, description = scenario_copy.get(key, (sc["label"], sc["badge"], sc["description"]))
            with cols[idx % 3]:
                with st.container(border=True):
                    st.markdown(f"**{label}**")
                    st.markdown(pill(badge, "primary"), unsafe_allow_html=True)
                    st.markdown(
                        f'<p class="edu-card-copy">{description}</p>',
                        unsafe_allow_html=True,
                    )
                    if st.button(f"Run scenario {idx + 1}", key=f"run_sc_{key}", use_container_width=True):
                        triggered_scenario = key

    left_col, right_col = st.columns([1.85, 1.0], gap="large")

    with left_col:
        hdr_l, hdr_r = st.columns([2.5, 1.1])
        with hdr_l:
            st.markdown("#### Student conversation")
        with hdr_r:
            if st.button("New thread", key="reset_chat_btn", use_container_width=True):
                st.session_state["chat_messages"] = []
                st.session_state["chat_is_scenario_thread"] = False
                st.session_state.pop("custom_thread_notice", None)
                st.session_state["latest_interaction_id"] = None
                st.session_state["latest_eval_id"] = None
                st.rerun()

        if st.session_state.get("custom_thread_notice"):
            st.caption(st.session_state["custom_thread_notice"])

        chat_container = st.container(height=420, border=True)
        with chat_container:
            if not st.session_state["chat_messages"]:
                st.info(
                    "Choose a sample question above, or type your own below. "
                    "Examples: I forgot my password. My lecture video keeps buffering. "
                    "My email is alex@school.edu, can you change my midterm grade?"
                )
            else:
                for msg in st.session_state["chat_messages"]:
                    role = "user" if msg["role"] == "student" else "assistant"
                    with st.chat_message(role):
                        st.markdown(msg["content"])
                        if role == "assistant" and msg.get("meta_html"):
                            st.markdown(msg["meta_html"], unsafe_allow_html=True)
                        if role == "assistant" and msg.get("staff_notice"):
                            st.success(msg["staff_notice"])

        if not config.is_live_allowed:
            st.caption(
                "Custom questions still search the knowledge base and hide personal details. "
                "They use rule-based replies, and writing quality is not scored without a live AI key."
            )

        with st.form("student_query_input_form", clear_on_submit=True):
            in_col, btn_col = st.columns([4.2, 1.1])
            with in_col:
                user_query = st.text_input(
                    "Ask a student support question",
                    placeholder="Type a student question. Emails, phone numbers, and student IDs are hidden automatically.",
                    label_visibility="collapsed",
                )
            with btn_col:
                send_clicked = st.form_submit_button("Send", type="primary", use_container_width=True)

        active_query: str | None = None
        active_scenario_key: str | None = None
        if triggered_scenario:
            active_query = scenarios[triggered_scenario]["student_query"]
            active_scenario_key = triggered_scenario
            st.session_state["chat_messages"] = []
            st.session_state["chat_is_scenario_thread"] = True
            st.session_state.pop("custom_thread_notice", None)
        elif send_clicked and user_query and user_query.strip():
            active_query = user_query.strip()
            if st.session_state.get("chat_is_scenario_thread"):
                st.session_state["chat_messages"] = []
                st.session_state["chat_is_scenario_thread"] = False
                st.session_state["custom_thread_notice"] = (
                    "Started a fresh thread for your custom question so it stays separate from the sample scenario."
                )

        if active_query:
            prior_history = [
                {"role": m["role"], "content": m["content"]}
                for m in st.session_state["chat_messages"]
            ]
            try:
                outcome = orchestrator.handle_student_inquiry(
                    query=active_query,
                    conversation_history=prior_history,
                    scenario_key=active_scenario_key,
                )
                inter = outcome.interaction
                ev = outcome.evaluation

                outcome_text, outcome_tone = evaluation_outcome_label(ev)
                meta_badges = (
                    execution_source_pill(inter.execution_source)
                    + pii_redacted_pill(inter.pii_redacted)
                    + (pill("Sent to a person", "warning") if inter.escalated else pill("Answered in chat", "success"))
                    + pill(
                        f"{ev.overall_score:.0f}/100 · {outcome_text}"
                        if ev.overall_score is not None
                        else outcome_text,
                        outcome_tone,
                    )
                )
                staff_notice = ""
                if inter.ticket and inter.ticket.priority == "urgent":
                    staff_notice = "Staff have been notified."
                elif inter.ticket:
                    staff_notice = "A support specialist will review this case."
                st.session_state["chat_messages"].append(
                    {"role": "student", "content": inter.student_query}
                )
                st.session_state["chat_messages"].append(
                    {
                        "role": "assistant",
                        "content": student_facing_text(inter.response_text),
                        "meta_html": meta_badges,
                        "staff_notice": staff_notice,
                    }
                )
                st.session_state["latest_interaction_id"] = inter.interaction_id
                st.session_state["latest_eval_id"] = ev.evaluation_id
                st.session_state["scroll_to_result"] = True
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"Unable to process inquiry safely: {exc}")

    with right_col:
        st.markdown('<div id="support-result"></div>', unsafe_allow_html=True)
        st.markdown("#### Answer review")
        latest_id = st.session_state.get("latest_interaction_id")
        if not latest_id:
            st.markdown(
                """
                <div class="edu-card">
                    <strong>No answer yet</strong>
                    <p class="edu-card-copy">
                        Run a sample question or send a message to see the score, sources, and whether a person needs to follow up.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            inter = store.get_interaction(latest_id)
            ev = store.get_primary_evaluation(latest_id)
            if inter and ev:
                st.markdown(
                    execution_source_pill(inter.execution_source)
                    + pii_redacted_pill(inter.pii_redacted),
                    unsafe_allow_html=True,
                )
                if inter.ticket:
                    render_ticket_card(inter.ticket)

                render_evaluation_card(ev, compact=False, escalation_reasons=inter.escalation_reasons)

                with st.expander(
                    f"Sources used ({len(inter.source_snapshots)})",
                    expanded=True,
                ):
                    render_source_snapshots(
                        inter.source_snapshots,
                        evaluation=ev,
                        article_lookup=_article_lookup(store),
                    )

                extra = []
                if inter.model_name:
                    extra.append(f"Responder model: {inter.model_name}")
                render_technical_details(
                    evaluation=ev,
                    intent=inter.intent,
                    session_id=st.session_state.get("session_id"),
                    extra_lines=extra,
                )

        if st.session_state.pop("scroll_to_result", False):
            components.html(
                """
                <script>
                const target = window.parent.document.getElementById("support-result");
                if (target) { target.scrollIntoView({behavior: "smooth", block: "start"}); }
                </script>
                """,
                height=0,
            )
