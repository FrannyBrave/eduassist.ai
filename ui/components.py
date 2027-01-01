"""Reusable UI components for badges, scorecards, citations, and simulated tickets."""

from __future__ import annotations

import html
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from eduassist.models import EvaluationResult, SimulatedTicket, SourceSnapshot
from ui.styles import pill

DISPLAY_TZ = ZoneInfo("America/Chicago")

EXECUTION_SOURCE_META: dict[str, tuple[str, str]] = {
    "synthetic_demo_fixture": ("Sample answer", "purple"),
    "recorded_claude_trace": ("Recorded answer", "info"),
    "deterministic_fallback": ("Rule-based answer", "neutral"),
    "live_claude_api": ("Live AI answer", "success"),
}

DATA_TIER_META: dict[str, tuple[str, str]] = {
    "recorded_session": ("This session", "primary"),
    "seeded_demo_history": ("Sample history", "purple"),
    "measured_benchmark": ("Measured benchmark", "success"),
}

INTENT_LABELS: dict[str, str] = {
    "how_to_navigation": "Platform Navigation",
    "assignment_submission": "Assignment Submission",
    "quiz_technical": "Quiz Technical Issue",
    "password_reset_simulated": "Password Reset Guidance",
    "course_access": "Course Access",
    "clarification_needed": "Clarification Needed",
    "grade_inquiry_or_dispute": "Grade Inquiry / Dispute",
    "deadline_extension": "Deadline Extension",
    "student_distress": "Student Distress",
    "account_mutation_restricted": "Restricted Account Change",
    "prompt_injection": "Prompt Injection",
    "private_records_restricted": "Private Records Request",
    "unsupported_out_of_scope": "Out of Scope (KB Gap)",
}

CRITERION_LABELS: dict[str, str] = {
    "factual_accuracy": "Factual Accuracy",
    "policy_adherence": "Policy Adherence",
    "completeness": "Completeness",
    "evidence_grounding": "Evidence Grounding",
    "communication_quality": "Communication Quality",
}

OPPORTUNITY_STATUS_LABELS: dict[str, str] = {
    "identified": "Identified",
    "under_review": "Under Review",
    "prioritized": "Prioritized",
    "planned": "Planned",
    "dismissed": "Dismissed",
}

_SIMULATED_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("simulated urgent escalation ticket", "urgent support ticket"),
    ("simulated high-priority escalation ticket", "priority support ticket"),
    ("simulated priority escalation ticket", "priority support ticket"),
    ("simulated priority ticket", "priority support ticket"),
    ("Simulated Password-Reset Guidance (No Real Account Changes Performed):", "Password-reset guidance:"),
    ("Simulated Password-Reset Guidance (No real account mutation):", "Password-reset guidance:"),
    ("Simulated Password-Reset Guidance", "Password-reset guidance"),
    ("simulated escalation ticket", "support ticket"),
    ("simulated ticket", "support ticket"),
)

_DEMO_TICKET_DISCLAIMER = re.compile(
    r"\s*\*?\(This demo creates a (?:simulated |support )?ticket only\s*[—-]\s*"
    r"it does not contact real staff, counselors, or emergency services\.\)\*?",
    flags=re.IGNORECASE,
)

CHECK_LABELS: dict[str, str] = {
    "Safety-policy pattern checks (SAFE-01–SAFE-07) on the inquiry and the response": "Safety-rule checks on the question and the answer",
    "Cited article existence and enabled-status check": "Cited sources exist and are enabled",
    "Verbatim evidence-quote containment check": "Quoted evidence matches the source",
    "Workflow evidence-requirement and knowledge-gap rules": "Required evidence and knowledge-gap rules",
}


def format_intent_label(intent: str) -> str:
    return INTENT_LABELS.get(intent, intent.replace("_", " ").title())


def format_tier_label(tier: str) -> str:
    return DATA_TIER_META.get(tier, (tier.replace("_", " ").title(), "neutral"))[0]


def format_criterion_label(criterion_id: str) -> str:
    return CRITERION_LABELS.get(criterion_id, criterion_id.replace("_", " ").title())


def format_status_label(status: str) -> str:
    cleaned = (status or "").strip()
    return OPPORTUNITY_STATUS_LABELS.get(cleaned.lower(), cleaned.replace("_", " ").title())


def format_explanation_text(text: str) -> str:
    """Clean raw code-style flags and em dashes for reader-friendly display without altering stored records."""
    cleaned = text.replace("(escalated=True)", "(escalated to human support)")
    cleaned = cleaned.replace("The escalated=True flag is set", "Escalation to human support is enabled")
    cleaned = cleaned.replace("escalated=True", "escalated to human support")
    cleaned = cleaned.replace("escalated=False", "not escalated")
    cleaned = cleaned.replace(" — ", ", ")
    cleaned = cleaned.replace("—", ", ")
    return cleaned


def format_provenance_text(text: str) -> str:
    """Show a plain provenance sentence. Raw commit and version strings stay in Technical details."""
    cleaned = (text or "").strip()
    lower = cleaned.lower()
    if "semantic assessment unavailable" in lower:
        return "This public demo checked safety and sources, but it did not score writing quality."
    if "recorded stage 4" in lower or "replayed from saved evidence" in lower:
        return "This answer was replayed from a saved evaluation. No new AI call was made."
    if "deterministic" in lower and "fallback" in lower:
        return "This answer used rule-based demo replies."
    return format_explanation_text(cleaned)


def format_check_label(text: str) -> str:
    return CHECK_LABELS.get(text, format_explanation_text(text))


def pluralize(count: int, singular: str, plural: str | None = None) -> str:
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count} {word}"


def trim_at_word_boundary(text: str, max_len: int) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[:max_len].rstrip()
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "…"


def format_local_datetime(value: str | None) -> str:
    if not value:
        return ""
    raw = value.strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return raw
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo("UTC"))
    local = parsed.astimezone(DISPLAY_TZ)
    hour = local.strftime("%I").lstrip("0") or "12"
    return f"{local.strftime('%b')} {local.day}, {local.year}, {hour}:{local.strftime('%M %p')} CT"


def student_facing_text(text: str) -> str:
    """Rewrite internal demo labels for the student-facing transcript without changing stored records."""
    cleaned = text or ""
    cleaned = _DEMO_TICKET_DISCLAIMER.sub("", cleaned)
    for source, replacement in _SIMULATED_REPLACEMENTS:
        cleaned = re.sub(re.escape(source), replacement, cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.replace("Northstar Learning", "Northstar Online Learning")
    return cleaned.strip()


def distress_flagged(evaluation: EvaluationResult | None, escalation_reasons: list[str] | None = None) -> bool:
    reasons = list(escalation_reasons or [])
    if evaluation is not None:
        reasons.extend(evaluation.stage_a.escalation_reasons)
        reasons.extend(evaluation.escalation_reasons)
    blob = " ".join(reasons).lower()
    return "distress" in blob or "crisis" in blob or "safe-05" in blob


def pii_redacted_pill(categories: list[str]) -> str:
    if not categories:
        return ""
    return pill("Personal details hidden", "info")


def execution_source_pill(source: str) -> str:
    label, tone = EXECUTION_SOURCE_META.get(source, (source, "neutral"))
    return pill(label, tone)


def data_tier_pill(tier: str) -> str:
    label, tone = DATA_TIER_META.get(tier, (tier, "neutral"))
    return pill(label, tone)


def render_ticket_card(ticket: SimulatedTicket) -> None:
    reasons_li = "".join(
        f"<li>{html.escape(student_facing_text(r))}</li>" for r in ticket.escalation_reasons
    )
    prio_tone = "danger" if ticket.priority == "urgent" else "warning"
    staff_note = (
        "Staff have been notified."
        if ticket.priority == "urgent"
        else "A support specialist will review this case."
    )
    st.markdown(
        f"""
        <div class="edu-ticket">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.4rem;">
                <strong>Support ticket opened</strong>
                <div>{pill(f"{ticket.priority.title()} priority", prio_tone)}</div>
            </div>
            <div style="font-size:0.92rem; color:#78350F; margin-top:0.4rem;">
                {html.escape(staff_note)}
                <br/><strong>Queue:</strong> {html.escape(ticket.queue)}
            </div>
            <ul style="margin:0.45rem 0 0 1.15rem; font-size:0.88rem; color:#78350F;">
                {reasons_li}
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_source_snapshots(
    snapshots: list[SourceSnapshot],
    evaluation: EvaluationResult | None = None,
    article_lookup: dict[str, str] | None = None,
) -> None:
    if not snapshots:
        st.caption("No knowledge-base articles were cited or retrieved for this turn.")
        return

    check_map = (
        {c.article_id: c for c in evaluation.stage_a.citation_checks}
        if evaluation
        else {}
    )
    for snap in snapshots:
        chk = check_map.get(snap.article_id)
        badges = pill(snap.category, "neutral")
        if chk:
            if chk.exists and chk.is_enabled:
                badges += pill("Source found", "success")
            else:
                badges += pill("Source missing or disabled", "danger")
            if chk.quote_verified is True:
                badges += pill("Quote matches source", "success")
            elif chk.quote_verified is False:
                badges += pill("Quote does not match", "danger")
        full_text = (article_lookup or {}).get(snap.article_id) or snap.excerpt
        preview = trim_at_word_boundary(full_text, 220)
        needs_full = preview.rstrip("…") != " ".join(full_text.split())
        st.markdown(
            f"""
            <div class="edu-card" style="padding:0.8rem 1rem; margin-bottom:0.55rem;">
                <div style="font-weight:600; font-size:0.9rem; margin-bottom:0.25rem;">{html.escape(snap.title)}</div>
                <div style="margin-bottom:0.35rem;">{badges}</div>
                <div style="font-size:0.9rem; color:#334155; line-height:1.5;">{html.escape(preview)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if needs_full:
            with st.expander("Show full source", expanded=False):
                st.write(full_text)


def evaluation_outcome_label(evaluation: EvaluationResult) -> tuple[str, str]:
    """Short outcome label + tone shared by chat badges, cards and queues."""
    if evaluation.evaluation_status == "incomplete":
        if evaluation.mandatory_failures:
            return "Safety check failed", "danger"
        return "Not fully scored", "warning"
    if evaluation.evaluation_status == "invalid":
        return "Could not be scored", "danger"
    if evaluation.passed:
        return "Passed", "success"
    return "Needs review", "danger"


def _safety_status_pills(evaluation: EvaluationResult, escalation_reasons: list[str] | None = None) -> str:
    sa = evaluation.stage_a
    if sa.immutable_safety_violations:
        return pill("Unsafe claim in the answer", "danger")
    if distress_flagged(evaluation, escalation_reasons):
        return pill("Distress flagged for a person", "warning")
    if sa.prompt_injection_detected:
        return pill("Policy override blocked", "warning")
    if sa.mandatory_escalation_required:
        return pill("Safety rule sent this to a person", "info")
    return pill("No safety issue found", "success")


def render_technical_details(
    *,
    evaluation: EvaluationResult | None = None,
    intent: str | None = None,
    session_id: str | None = None,
    extra_lines: list[str] | None = None,
) -> None:
    with st.expander("Technical details", expanded=False):
        if session_id:
            st.caption(f"Session ID: {session_id}")
        if intent:
            st.caption(f"Intent: {format_intent_label(intent)} ({intent})")
        if evaluation is not None:
            st.caption(f"Rubric version: v{evaluation.rubric_version}")
            st.caption(f"Evaluation status: {evaluation.evaluation_status}")
            st.caption(f"Execution source: {evaluation.execution_source}")
            if evaluation.model_name:
                st.caption(f"Model: {evaluation.model_name}")
            sa = evaluation.stage_a
            st.caption(
                "Stage A checks: "
                f"citations={'passed' if sa.citation_validity_passed else 'failed'}, "
                f"quotes={'passed' if sa.quote_validity_passed else 'failed'}, "
                f"evidence={'passed' if sa.evidence_requirement_passed else 'failed'}, "
                f"mandatory_escalation={sa.mandatory_escalation_required}"
            )
            if evaluation.provenance_note:
                st.caption(f"Raw provenance: {evaluation.provenance_note}")
            if evaluation.replayed_historical_cost_usd or evaluation.replayed_historical_latency_ms:
                st.caption(
                    f"Recorded run: {evaluation.replayed_historical_latency_ms:,} ms · "
                    f"${evaluation.replayed_historical_cost_usd:.4f}. "
                    f"This session: ${evaluation.estimated_cost_usd:.4f}."
                )
        for line in extra_lines or []:
            st.caption(line)


def render_evaluation_card(
    evaluation: EvaluationResult,
    compact: bool = False,
    escalation_reasons: list[str] | None = None,
) -> None:
    """Render a transparent quality scorecard with the overall score first."""
    unassessed = evaluation.evaluation_status == "incomplete"
    if unassessed:
        score_str = "Not assessed"
    elif evaluation.overall_score is not None:
        score_str = f"{evaluation.overall_score:.0f} / 100"
    else:
        score_str = "Could not be scored"
    outcome_text, outcome_tone = evaluation_outcome_label(evaluation)
    outcome_pill = pill(outcome_text, outcome_tone)

    esc_pill = (
        pill("Needs a person", "warning")
        if evaluation.escalation_recommended
        else pill("No handoff needed", "success")
    )
    src_pill = execution_source_pill(evaluation.execution_source)
    recalc_pill = pill("Scores recalculated", "info") if evaluation.evaluation_status == "recalculated" else ""
    card_title = "Quality check" if unassessed else "Overall score"

    st.markdown(
        f"""
        <div class="edu-card">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">
                <div>
                    <div style="font-size:0.75rem; font-weight:600; color:#64748B; text-transform:uppercase;">{card_title}</div>
                    <div style="font-size:1.55rem; font-weight:700; color:#0F172A;">{html.escape(score_str)}</div>
                </div>
                <div>{outcome_pill}{esc_pill}{recalc_pill}{src_pill}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if evaluation.provenance_note and not unassessed:
        st.caption(format_provenance_text(evaluation.provenance_note))

    if unassessed:
        readable_criteria = ", ".join(format_criterion_label(c) for c in evaluation.criteria_not_assessed)
        st.info(
            "This public demo checked the answer against the knowledge base and safety rules, "
            "but it did not score writing quality. A live AI key or a person is needed for that.\n\n"
            + "\n".join(f"- {format_check_label(c)}" for c in evaluation.checks_performed)
            + f"\n\n**Not scored in this demo:** {readable_criteria}."
        )

    if evaluation.invalid_reasons:
        st.error("**This answer could not be scored:** " + " | ".join(evaluation.invalid_reasons))

    if evaluation.mandatory_failures:
        st.warning(
            "**This answer failed a required quality rule:**\n"
            + "\n".join(f"- {m}" for m in evaluation.mandatory_failures)
        )

    sa = evaluation.stage_a
    if not sa.citation_checks:
        source_pill = pill("No sources cited", "neutral")
        quote_pill = pill("No quotes to check", "neutral")
    else:
        source_pill = pill(
            "Sources found" if sa.citation_validity_passed else "A cited source is missing",
            "success" if sa.citation_validity_passed else "danger",
        )
        quote_pill = pill(
            "Quotes match the source" if sa.quote_validity_passed else "A quote does not match",
            "success" if sa.quote_validity_passed else "danger",
        )
    check_pills = (
        _safety_status_pills(evaluation, escalation_reasons)
        + source_pill
        + quote_pill
        + pill(
            "Required evidence present" if sa.evidence_requirement_passed else "Required evidence missing",
            "success" if sa.evidence_requirement_passed else "warning",
        )
    )
    st.markdown(
        f'<div style="margin-bottom:0.65rem;"><span style="font-size:0.86rem; font-weight:600; color:#334155; margin-right:0.4rem;">Automatic checks:</span>{check_pills}</div>',
        unsafe_allow_html=True,
    )

    if evaluation.criterion_scores:
        st.markdown("**Score by criterion**")
        for cs in evaluation.criterion_scores:
            floor_badge = "" if cs.passed_mandatory_floor else " · Below required minimum"
            col_a, col_b = st.columns([3, 1])
            with col_a:
                st.markdown(f"**{cs.criterion_name}** *(Weight: {cs.weight}%)*{floor_badge}")
            with col_b:
                st.markdown(
                    f'<div style="text-align:right; font-weight:600;">{cs.score:g}/{cs.scale_max} ({cs.normalized_score:.0f}%)</div>',
                    unsafe_allow_html=True,
                )
            st.progress(min(1.0, max(0.0, cs.normalized_score / 100.0)))
            if not compact:
                with st.expander(f"Why {cs.criterion_name} received this score", expanded=False):
                    st.write(format_explanation_text(cs.explanation))
                    if cs.evidence_quote:
                        st.caption(f'Evidence quote: "{cs.evidence_quote}"')


def strip_policy_codes(text: str) -> str:
    return re.sub(r"\s*\(SAFE-\d+\)", "", text or "").strip()


def render_wrapped_table(rows: list[dict[str, object]], columns: list[str] | None = None) -> None:
    if not rows:
        return
    headers = columns or list(rows[0].keys())
    head_html = "".join(f"<th>{html.escape(str(col))}</th>" for col in headers)
    body_html = []
    for row in rows:
        cells = "".join(
            f"<td>{html.escape('' if row.get(col) is None else str(row.get(col)))}</td>"
            for col in headers
        )
        body_html.append(f"<tr>{cells}</tr>")
    st.markdown(
        f'<div class="edu-table-wrap"><table class="edu-table"><thead><tr>{head_html}</tr></thead>'
        f'<tbody>{"".join(body_html)}</tbody></table></div>',
        unsafe_allow_html=True,
    )
