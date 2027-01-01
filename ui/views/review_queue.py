"""View 4: Human Review Queue (Immutable AI audit trail + separate response disposition & evaluator agreement)."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from eduassist.analytics import needs_human_review
from eduassist.export_utils import dataframe_to_safe_csv
from eduassist.integrations import (
    INTEGRATION_TARGETS,
    build_escalation_export_rows,
    simulate_webhook_dispatch,
)
from eduassist.models import HumanReviewRecord
from eduassist.storage import SessionStore
from ui.components import (
    data_tier_pill,
    execution_source_pill,
    format_local_datetime,
    pii_redacted_pill,
    render_evaluation_card,
    render_source_snapshots,
    render_technical_details,
    render_ticket_card,
    student_facing_text,
    trim_at_word_boundary,
)
from ui.styles import pill, render_page_header


def _article_lookup(store: SessionStore) -> dict[str, str]:
    return {article.article_id: article.content for article in store.list_kb_articles(include_disabled=True)}


def _queue_priority(inter) -> str:
    if inter.ticket and inter.ticket.priority:
        return inter.ticket.priority.title()
    if inter.escalated:
        return "High"
    return "Normal"


def _queue_status(inter, ev, revs) -> str:
    if revs:
        return "Reviewed"
    if needs_human_review(inter, ev, revs):
        return "Needs review"
    if ev and ev.evaluation_status == "incomplete":
        return "Checks only"
    return "Passed"


def render_review_queue(store: SessionStore) -> None:
    render_page_header(
        "Human Review Queue",
        "Review flagged answers, keep the original response, and record a separate decision and evaluator judgment.",
        badges_html=pill("Reviewer name is self-declared", "warning")
        + pill("Original answers stay unchanged", "info"),
    )

    flash = st.session_state.pop("review_flash", None)
    if flash:
        st.success(flash)

    f1, f2 = st.columns([1.4, 1.0])
    with f1:
        queue_filter = st.selectbox(
            "Queue filter",
            options=["Needs review", "All escalated", "Failed quality check", "Not fully scored", "Reviewed", "All interactions"],
            index=0,
        )
    with f2:
        tier_filter = st.selectbox(
            "Data source",
            options=["All sources", "This session only", "Sample history only"],
            index=0,
        )

    tier_param = (
        "recorded_session"
        if tier_filter == "This session only"
        else ("seeded_demo_history" if tier_filter == "Sample history only" else None)
    )
    interactions = store.list_interactions(data_source_tier=tier_param)
    primary_evals = {e.interaction_id: e for e in store.list_evaluations(primary_only=True)}
    reviews_all = store.list_human_reviews()
    reviews_by_inter: dict[str, list[HumanReviewRecord]] = {}
    for r in reviews_all:
        reviews_by_inter.setdefault(r.interaction_id, []).append(r)

    filtered = []
    for inter in interactions:
        ev = primary_evals.get(inter.interaction_id)
        revs = reviews_by_inter.get(inter.interaction_id, [])
        if queue_filter == "Needs review" and not needs_human_review(inter, ev, revs):
            continue
        if queue_filter == "All escalated" and not inter.escalated:
            continue
        if queue_filter == "Failed quality check" and (ev is None or ev.passed or ev.evaluation_status == "incomplete"):
            continue
        if queue_filter == "Not fully scored" and (ev is None or ev.evaluation_status != "incomplete"):
            continue
        if queue_filter == "Reviewed" and not revs:
            continue
        filtered.append(inter)

    if not filtered:
        st.info(
            f"No interactions match **{queue_filter}** under **{tier_filter}**. "
            "Run a scenario in Student Support, or switch filters above."
        )
        return

    left_q, right_d = st.columns([1.0, 1.55], gap="large")

    with left_q:
        st.markdown(f"#### Queue items ({len(filtered)})")
        labels = []
        id_by_label = {}
        for idx, inter in enumerate(filtered, start=1):
            ev = primary_evals.get(inter.interaction_id)
            revs = reviews_by_inter.get(inter.interaction_id, [])
            preview = trim_at_word_boundary(inter.student_query, 64)
            lbl = f"{_queue_priority(inter)} · {_queue_status(inter, ev, revs)} · {preview}"
            if lbl in id_by_label:
                lbl = f"{lbl} ({idx})"
            labels.append(lbl)
            id_by_label[lbl] = inter.interaction_id

        chosen_label = st.radio(
            "Select an interaction to inspect",
            options=labels,
            label_visibility="collapsed",
            key="review_queue_selected_radio",
        )
        selected_id = id_by_label[chosen_label]

        esc_rows = build_escalation_export_rows(filtered, primary_evals)
        if esc_rows:
            st.download_button(
                f"Export escalations CSV ({len(esc_rows)})",
                data=dataframe_to_safe_csv(pd.DataFrame(esc_rows)),
                file_name="eduassist_escalations_export.csv",
                mime="text/csv",
                use_container_width=True,
            )

    with right_d:
        inter = store.get_interaction(selected_id)
        ev = primary_evals.get(selected_id)
        revs = reviews_by_inter.get(selected_id, [])

        if not inter or not ev:
            st.warning("Selected interaction or primary evaluation could not be loaded.")
            return

        st.markdown("#### Selected answer")
        st.markdown(
            pill(_queue_priority(inter) + " priority", "warning" if inter.escalated else "neutral")
            + pill(_queue_status(inter, ev, revs), "info")
            + data_tier_pill(inter.data_source_tier)
            + execution_source_pill(inter.execution_source)
            + pii_redacted_pill(inter.pii_redacted),
            unsafe_allow_html=True,
        )
        st.caption(trim_at_word_boundary(inter.student_query, 140))

        if inter.ticket:
            render_ticket_card(inter.ticket)

        with st.container(border=True):
            st.caption("Original student question")
            st.markdown(inter.student_query)
            st.divider()
            st.caption("Original answer, kept unchanged")
            st.markdown(student_facing_text(inter.response_text))

        st.markdown("#### Record a review decision")
        disposition = st.selectbox(
            "Response decision",
            options=["", "approved", "corrected", "rejected"],
            format_func=lambda v: {
                "": "Choose a decision",
                "approved": "Approved",
                "corrected": "Corrected",
                "rejected": "Rejected",
            }[v],
            key=f"review_disposition_{inter.interaction_id}",
        )
        evaluator_agreement = st.selectbox(
            "Evaluator agreement",
            options=["", "agree", "partially_agree", "disagree"],
            format_func=lambda v: {
                "": "Choose agreement",
                "agree": "Agree",
                "partially_agree": "Partially agree",
                "disagree": "Disagree",
            }[v],
            key=f"review_agreement_{inter.interaction_id}",
        )
        st.caption(
            "Record these separately. If the answer was flawed and the evaluator correctly failed it, choose Corrected and Agree."
        )

        with st.form(f"human_review_form_{inter.interaction_id}"):
            reviewer_name = st.text_input(
                "Reviewer name",
                value=st.session_state.get("last_reviewer_name", "Jordan Taylor (QA Reviewer)"),
            )
            corrected_text = ""
            if disposition == "corrected":
                corrected_text = st.text_area(
                    "Corrected response",
                    height=100,
                    placeholder="Write the corrected student-facing response. The original answer stays unchanged.",
                )
            notes = st.text_area("Review notes", height=75)

            if st.form_submit_button("Submit review decision", type="primary"):
                if not disposition or not evaluator_agreement:
                    st.error("Choose both a response decision and an evaluator agreement before submitting.")
                else:
                    try:
                        record = HumanReviewRecord(
                            interaction_id=inter.interaction_id,
                            evaluation_id=ev.evaluation_id,
                            reviewer_name=reviewer_name.strip(),
                            response_disposition=disposition,
                            evaluator_agreement=evaluator_agreement,
                            corrected_response=corrected_text.strip(),
                            notes=notes.strip(),
                        )
                        store.save_human_review(record)
                        st.session_state["last_reviewer_name"] = reviewer_name.strip()
                        st.session_state["review_flash"] = (
                            "Review saved. The original answer and evaluation are unchanged."
                        )
                        st.rerun()
                    except (ValidationError, ValueError) as exc:
                        st.error(f"Could not save this review: {exc}")

        render_evaluation_card(ev, compact=False, escalation_reasons=inter.escalation_reasons)

        with st.expander(f"Full conversation ({len(inter.conversation)} turns)", expanded=False):
            for turn in inter.conversation:
                role = "Student" if turn.get("role") in {"student", "user"} else "Assistant"
                content = turn.get("content", "")
                if role == "Assistant":
                    content = student_facing_text(content)
                st.markdown(f"**{role}:** {content}")

        with st.expander(f"Sources and citation checks ({len(inter.source_snapshots)})", expanded=False):
            render_source_snapshots(
                inter.source_snapshots,
                evaluation=ev,
                article_lookup=_article_lookup(store),
            )

        if inter.escalated or inter.ticket:
            with st.expander("Helpdesk export", expanded=False):
                st.caption(
                    "Preview a signed escalation payload for Zendesk, Salesforce, or Canvas. "
                    "Personal details are hidden first. The public demo does not send a live network call."
                )
                target_key = st.selectbox(
                    "Target connector",
                    options=list(INTEGRATION_TARGETS.keys()),
                    format_func=lambda k: INTEGRATION_TARGETS[k]["label"],
                    key=f"webhook_target_{inter.interaction_id}",
                )
                preview_receipt = simulate_webhook_dispatch(inter, ev, target=target_key)
                act_c1, act_c2 = st.columns(2)
                with act_c1:
                    if st.button(
                        f"Simulate dispatch to {preview_receipt.target_label}",
                        key=f"dispatch_webhook_{inter.interaction_id}",
                        type="primary",
                        use_container_width=True,
                    ):
                        log = st.session_state.setdefault("webhook_dispatch_log", {})
                        log[inter.interaction_id] = preview_receipt
                        st.success(
                            f"{preview_receipt.status_label} · Endpoint: `{preview_receipt.endpoint}` · "
                            f"Idempotency Key: `{preview_receipt.idempotency_key}`"
                        )
                with act_c2:
                    st.download_button(
                        "Download signed payload (JSON)",
                        data=preview_receipt.payload_json.encode("utf-8"),
                        file_name=f"{inter.interaction_id}_{target_key}_escalation.json",
                        mime="application/json",
                        use_container_width=True,
                    )

                last_receipt = st.session_state.get("webhook_dispatch_log", {}).get(inter.interaction_id)
                if last_receipt:
                    st.caption(
                        f"Last simulated delivery: {last_receipt.status_label} to "
                        f"**{last_receipt.target_label}** at {format_local_datetime(last_receipt.dispatched_at)}"
                    )

                st.code(
                    f"POST {preview_receipt.endpoint}\n"
                    f"X-EduAssist-Event: {preview_receipt.payload['event_type']}\n"
                    f"X-EduAssist-Idempotency-Key: {preview_receipt.idempotency_key}\n"
                    f"X-EduAssist-Signature: {preview_receipt.signature_header}",
                    language="text",
                )
                st.json(preview_receipt.payload)

        st.markdown(f"#### Decision history ({len(revs)})")
        if not revs:
            st.caption("No human review recorded yet for this interaction.")
        else:
            for r in revs:
                disp_tone = "success" if r.response_disposition == "approved" else ("warning" if r.response_disposition == "corrected" else "danger")
                agr_tone = "success" if r.evaluator_agreement == "agree" else ("warning" if r.evaluator_agreement == "partially_agree" else "danger")
                with st.container(border=True):
                    st.markdown(
                        f"**{html.escape(r.reviewer_name)}** · <span style='font-size:0.86rem; color:#334155;'>{html.escape(format_local_datetime(r.created_at))}</span><br/>"
                        + pill(r.response_disposition.title(), disp_tone)
                        + pill(r.evaluator_agreement.replace("_", " ").title(), agr_tone),
                        unsafe_allow_html=True,
                    )
                    if r.corrected_response:
                        st.markdown("**Corrected response:**")
                        st.info(r.corrected_response)
                    if r.notes:
                        st.markdown(f"**Notes:** {r.notes}")

        render_technical_details(
            evaluation=ev,
            intent=inter.intent,
            session_id=st.session_state.get("session_id"),
            extra_lines=[f"Interaction ID: {inter.interaction_id}"],
        )
