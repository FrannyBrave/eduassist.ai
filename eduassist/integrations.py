"""Helpdesk and LMS escalation webhook payloads, HMAC signing, and operational CSV export.

Provides a zero-network dispatch simulator for Public Demo Mode so reviewers can inspect
how EduAssist routes escalated student inquiries to Zendesk Support, Salesforce Service Cloud,
or Canvas LMS Support queues with PII already redacted and HMAC-SHA256 webhook signatures.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any, Literal

from eduassist.guardrails import redact_pii
from eduassist.models import EvaluationResult, SupportInteraction, utc_now_iso

IntegrationTarget = Literal["zendesk", "salesforce", "canvas_lms"]

INTEGRATION_TARGETS: dict[IntegrationTarget, dict[str, str]] = {
    "zendesk": {
        "label": "Zendesk Support",
        "endpoint": "https://northstar-demo.zendesk.com/api/v2/tickets.json",
        "event_type": "eduassist.escalation.zendesk_ticket",
    },
    "salesforce": {
        "label": "Salesforce Service Cloud",
        "endpoint": "https://northstar-demo.my.salesforce.com/services/data/v61.0/sobjects/Case",
        "event_type": "eduassist.escalation.salesforce_case",
    },
    "canvas_lms": {
        "label": "Canvas LMS Support Queue",
        "endpoint": "https://northstar-demo.instructure.com/api/v1/support_escalations",
        "event_type": "eduassist.escalation.canvas_lms_queue",
    },
}

DEFAULT_DEMO_WEBHOOK_SECRET = "demo-hmac-signing-key-not-for-production"


@dataclass(frozen=True)
class SimulatedWebhookReceipt:
    delivery_id: str
    target: IntegrationTarget
    target_label: str
    endpoint: str
    status_code: int
    status_label: str
    idempotency_key: str
    signature_header: str
    dispatched_at: str
    payload: dict[str, Any]
    payload_json: str
    is_simulated: bool = True


def sign_webhook_payload(payload_bytes: bytes, secret: str = DEFAULT_DEMO_WEBHOOK_SECRET) -> str:
    """Compute an HMAC-SHA256 webhook signature header value."""
    digest = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook_signature(
    payload_bytes: bytes,
    signature_header: str,
    secret: str = DEFAULT_DEMO_WEBHOOK_SECRET,
) -> bool:
    """Constant-time verification of an HMAC-SHA256 webhook signature."""
    expected = sign_webhook_payload(payload_bytes, secret=secret)
    return hmac.compare_digest(expected, signature_header)


def build_escalation_webhook_payload(
    interaction: SupportInteraction,
    evaluation: EvaluationResult | None,
    target: IntegrationTarget = "zendesk",
) -> dict[str, Any]:
    """Build a PII-safe, connector-specific escalation payload for external helpdesk/LMS systems."""
    meta = INTEGRATION_TARGETS[target]
    ticket = interaction.ticket
    safe_query, extra_pii = redact_pii(interaction.student_query)
    pii_categories = list(dict.fromkeys(list(interaction.pii_redacted) + extra_pii))

    priority = ticket.priority if ticket else "high"
    queue = ticket.queue if ticket else "Student Support Escalations"
    summary = ticket.summary if ticket else f"Escalated {interaction.intent.replace('_', ' ')} inquiry"
    reasons = (
        list(ticket.escalation_reasons)
        if ticket and ticket.escalation_reasons
        else list(interaction.escalation_reasons or ["Escalated for human specialist review."])
    )
    score_val = evaluation.overall_score if evaluation and evaluation.overall_score is not None else None
    eval_status = evaluation.evaluation_status if evaluation else "not_available"
    rubric_ver = evaluation.rubric_version if evaluation else None

    if target == "zendesk":
        connector_body: dict[str, Any] = {
            "ticket": {
                "subject": f"[EduAssist][{priority.upper()}] {summary}",
                "priority": "urgent" if priority == "urgent" else "high",
                "group_name": queue,
                "tags": [
                    "eduassist_ai",
                    f"intent_{interaction.intent}",
                    "pii_masked" if pii_categories else "pii_clean",
                ],
                "custom_fields": {
                    "interaction_id": interaction.interaction_id,
                    "rubric_version": rubric_ver,
                    "rubric_score": score_val,
                    "evaluation_status": eval_status,
                    "cited_kb_articles": interaction.citations,
                },
                "comment": {
                    "public": False,
                    "body": (
                        f"Student Inquiry (PII masked): {safe_query}\n\n"
                        f"Escalation Reasons: {'; '.join(reasons)}\n"
                        f"AI Draft Response: {interaction.response_text}"
                    ),
                },
            }
        }
    elif target == "salesforce":
        connector_body = {
            "Subject": f"[EduAssist] {summary}",
            "Priority": "Critical" if priority == "urgent" else "High",
            "Origin": "EduAssist AI Support",
            "Status": "New",
            "Owner_Queue__c": queue,
            "Interaction_Id__c": interaction.interaction_id,
            "Intent__c": interaction.intent,
            "Rubric_Score__c": score_val,
            "PII_Redacted__c": bool(pii_categories),
            "Escalation_Reasons__c": "; ".join(reasons),
            "Description": safe_query,
        }
    else:
        connector_body = {
            "lms_queue": queue,
            "urgency": priority,
            "interaction_id": interaction.interaction_id,
            "intent": interaction.intent,
            "student_inquiry_redacted": safe_query,
            "pii_redacted_fields": pii_categories,
            "escalation_reasons": reasons,
            "quality_audit": {
                "rubric_version": rubric_ver,
                "overall_score": score_val,
                "evaluation_status": eval_status,
                "prompt_injection_detected": (
                    evaluation.stage_a.prompt_injection_detected if evaluation else False
                ),
            },
            "cited_kb_articles": interaction.citations,
        }

    return {
        "event_type": meta["event_type"],
        "idempotency_key": f"esc:{target}:{interaction.interaction_id}",
        "timestamp": utc_now_iso(),
        "source": "eduassist-ai",
        "target_system": target,
        "privacy": {
            "pii_redaction_applied": True,
            "redacted_categories": pii_categories,
        },
        "data": connector_body,
    }


def simulate_webhook_dispatch(
    interaction: SupportInteraction,
    evaluation: EvaluationResult | None,
    target: IntegrationTarget = "zendesk",
    *,
    signing_secret: str = DEFAULT_DEMO_WEBHOOK_SECRET,
) -> SimulatedWebhookReceipt:
    """Create a signed webhook payload and return a deterministic simulated delivery receipt."""
    meta = INTEGRATION_TARGETS[target]
    payload = build_escalation_webhook_payload(interaction, evaluation, target=target)
    payload_json = json.dumps(payload, indent=2, sort_keys=False)
    sig = sign_webhook_payload(payload_json.encode("utf-8"), secret=signing_secret)
    delivery_hash = hashlib.sha256(
        f"{payload['idempotency_key']}:{payload['timestamp']}".encode("utf-8")
    ).hexdigest()[:10]

    return SimulatedWebhookReceipt(
        delivery_id=f"sim-dlv-{delivery_hash}",
        target=target,
        target_label=meta["label"],
        endpoint=meta["endpoint"],
        status_code=200,
        status_label="200 OK (Simulated Local Dispatch)",
        idempotency_key=payload["idempotency_key"],
        signature_header=sig,
        dispatched_at=payload["timestamp"],
        payload=payload,
        payload_json=payload_json,
        is_simulated=True,
    )


def build_escalation_export_rows(
    interactions: list[SupportInteraction],
    primary_evals: dict[str, EvaluationResult],
) -> list[dict[str, Any]]:
    """Build clean operational rows for CSV export of escalated student interactions."""
    rows: list[dict[str, Any]] = []
    for inter in interactions:
        if not inter.escalated and not inter.ticket:
            continue
        ev = primary_evals.get(inter.interaction_id)
        safe_query, _ = redact_pii(inter.student_query)
        rows.append(
            {
                "Interaction ID": inter.interaction_id,
                "Ticket ID": inter.ticket.ticket_id if inter.ticket else "",
                "Priority": (inter.ticket.priority if inter.ticket else "high").upper(),
                "Routing Queue": inter.ticket.queue if inter.ticket else "Student Support Escalations",
                "Intent": inter.intent.replace("_", " ").title(),
                "Rubric Score": (
                    f"{ev.overall_score:.1f}" if ev and ev.overall_score is not None else "Not Scored"
                ),
                "PII Masked": ", ".join(inter.pii_redacted) if inter.pii_redacted else "None",
                "Escalation Reasons": "; ".join(inter.escalation_reasons),
                "Student Inquiry (Redacted)": safe_query,
                "Created At": inter.created_at,
            }
        )
    return rows
