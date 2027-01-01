"""View 5: Quality & Product Intelligence (Strictly separated analytics + RICE Product Opportunity backlog)."""

from __future__ import annotations

import html
import json
import pandas as pd
import plotly.express as px
import streamlit as st
from pydantic import ValidationError

from eduassist.analytics import (
    PROPOSED_INSTITUTIONAL_KPIS,
    compute_operational_analytics,
    compute_product_intelligence,
)
from eduassist.config import EVALS_DIR
from eduassist.export_utils import dataframe_to_safe_csv
from eduassist.models import DataSourceTier, ProductOpportunity
from eduassist.storage import SessionStore
from ui.components import (
    format_intent_label,
    format_status_label,
    format_tier_label,
    pluralize,
    render_wrapped_table,
    strip_policy_codes,
    trim_at_word_boundary,
)
from ui.styles import PALETTE, pill, render_kpi_card, render_page_header


def _render_analytics_tab(store: SessionStore) -> None:
    st.markdown(
        """
        <div class="edu-banner">
            <strong>Strict Data-Source Separation:</strong> Recorded session interactions, pre-loaded synthetic demo history,
            Stage 4 measured AI benchmarks, and proposed institutional KPIs are never blended into a single misleading metric.
        </div>
        """,
        unsafe_allow_html=True,
    )

    tier_choice = st.radio(
        "Select Operational Data Source Tier",
        options=["seeded_demo_history", "recorded_session"],
        horizontal=True,
        format_func=lambda t: (
            "Tier 2: Seeded Synthetic Demo History (12 baseline cases)"
            if t == "seeded_demo_history"
            else "Tier 1: Your Interactive Session (interactions you ran in this browser session)"
        ),
        key="analytics_tier_radio",
    )
    tier: DataSourceTier = tier_choice  # type: ignore[assignment]
    tier_label = format_tier_label(tier)
    report = compute_operational_analytics(store, data_source_tier=tier)

    if report.inquiry_volume == 0:
        st.info(
            "No interactions recorded yet in **Tier 1 (Interactive Session)**. "
            "Run one or more scenarios in the **Student Support Assistant**, or switch to **Tier 2 (Seeded Demo History)** above to explore populated analytics."
        )
    else:
        # Row 1 KPI cards with explicit denominators
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Inquiry Volume", str(report.inquiry_volume), f"Source: {tier_label}")
        with k2:
            render_kpi_card(
                "Rubric Pass Rate",
                report.pass_rate.pct_display,
                f"{report.pass_rate.fraction_display} rubric-scored evals ({report.invalid_evaluation_count} invalid); "
                f"{report.unassessed_evaluation_count} not semantically assessed (excluded)",
                accent=PALETTE["success"],
            )
        with k3:
            mean_str = f"{report.mean_quality_score:.1f}/100" if report.mean_quality_score is not None else "N/A"
            render_kpi_card("Mean Quality Score", mean_str, f"Across {len(report.quality_scores)} rubric-scored evaluations")
        with k4:
            render_kpi_card(
                "Escalation Rate",
                report.escalation_rate.pct_display,
                f"{report.escalation_rate.fraction_display} inquiries escalated",
                accent=PALETTE["warning"],
            )

        st.write("")
        k5, k6, k7, k8 = st.columns(4)
        with k5:
            render_kpi_card(
                "Review Backlog",
                str(report.review_backlog_count),
                f"{pluralize(report.reviewed_interactions_count, 'interaction')} reviewed",
            )
        with k6:
            render_kpi_card(
                "Evaluator Agreement",
                report.evaluator_agreement_rate.pct_display,
                f"{report.evaluator_agreement_rate.fraction_display} explicit 'Agree' judgments",
                accent=PALETTE["primary"],
            )
        with k7:
            render_kpi_card(
                "Policy Violation Rate",
                report.policy_violation_rate.pct_display,
                f"{report.policy_violation_rate.fraction_display} safety-pattern violations in responses",
                accent=PALETTE["danger"],
            )
        with k8:
            render_kpi_card(
                "Unsupported / Gap Rate",
                report.unsupported_response_rate.pct_display,
                f"{report.unsupported_response_rate.fraction_display} citation/quote/KB gaps",
            )

        st.write("")
        ch1, ch2 = st.columns(2, gap="large")
        with ch1:
            st.markdown("#### Intent Distribution")
            intent_df = pd.DataFrame(
                [{"Intent": format_intent_label(k), "Count": v} for k, v in report.intent_distribution.items()]
            ).sort_values("Count", ascending=True)
            fig_intent = px.bar(
                intent_df,
                x="Count",
                y="Intent",
                orientation="h",
                color_discrete_sequence=[PALETTE["primary"]],
            )
            fig_intent.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
            fig_intent.update_xaxes(dtick=1, tickformat="d")
            st.plotly_chart(fig_intent, use_container_width=True)

        with ch2:
            st.markdown("#### Quality Score Distribution")
            if report.quality_scores:
                score_df = pd.DataFrame({"Quality Score": report.quality_scores})
                fig_score = px.histogram(
                    score_df,
                    x="Quality Score",
                    nbins=10,
                    range_x=[0, 105],
                    color_discrete_sequence=[PALETTE["info"]],
                )
                fig_score.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
                fig_score.update_yaxes(dtick=1, tickformat="d")
                st.plotly_chart(fig_score, use_container_width=True)
            else:
                st.caption("No valid numerical scores available yet.")

        ch3, ch4 = st.columns(2, gap="large")
        with ch3:
            st.markdown("#### Human Review Dispositions vs. Evaluator Agreement")
            st.caption("Tracked separately so correcting a bad AI response that the evaluator caught still counts as Evaluator Agreement.")
            rev_rows = []
            for k, v in report.review_disposition_distribution.items():
                rev_rows.append({"Dimension": "Response Disposition", "Outcome": k.replace("_", " ").title(), "Count": v})
            for k, v in report.evaluator_agreement_distribution.items():
                rev_rows.append({"Dimension": "Evaluator Agreement", "Outcome": k.replace("_", " ").title(), "Count": v})
            if rev_rows:
                rev_df = pd.DataFrame(rev_rows)
                fig_rev = px.bar(
                    rev_df,
                    x="Dimension",
                    y="Count",
                    color="Outcome",
                    barmode="group",
                    color_discrete_sequence=[PALETTE["primary"], PALETTE["success"], PALETTE["warning"], PALETTE["danger"], PALETTE["purple"]],
                )
                fig_rev.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
                fig_rev.update_yaxes(dtick=1, tickformat="d")
                st.plotly_chart(fig_rev, use_container_width=True)
            else:
                st.info("No human reviews recorded yet in this data tier.")

        with ch4:
            st.markdown("#### Rubric Version Performance & Operational Telemetry")
            if report.rubric_version_breakdown:
                rubric_df = pd.DataFrame(
                    [
                        {
                            "Rubric version": row["rubric_version"],
                            "Evaluations": row["evaluations"],
                            "Pass rate %": row["pass_rate_pct"],
                            "Mean score": row["mean_score"],
                        }
                        for row in report.rubric_version_breakdown
                    ]
                )
                render_wrapped_table(rubric_df.to_dict("records"))
            lat_str = f"{report.mean_latency_ms:.0f} ms" if report.mean_latency_ms is not None else "N/A"
            hist_lat = (
                f"{report.replayed_historical_mean_latency_ms:,.0f} ms"
                if report.replayed_historical_mean_latency_ms is not None
                else "N/A"
            )
            st.markdown(
                f"""
                <div class="edu-card">
                    <strong>Current Execution Telemetry ({html.escape(tier_label)})</strong><br/>
                    <span style="font-size:0.86rem; color:#475569;">
                        Mean Processing Duration (this app, now): <strong>{lat_str}</strong> &nbsp;|&nbsp;
                        API Input Tokens: <strong>{report.total_input_tokens:,}</strong> &nbsp;|&nbsp;
                        API Output Tokens: <strong>{report.total_output_tokens:,}</strong> &nbsp;|&nbsp;
                        Newly Incurred API Cost (calculated): <strong>${report.total_estimated_cost_usd:.4f}</strong>
                    </span>
                    <hr style="margin:0.5rem 0;"/>
                    <strong>Historical Recorded Executions Replayed</strong><br/>
                    <span style="font-size:0.86rem; color:#475569;">
                        Replayed interactions: <strong>{report.replayed_interaction_count}</strong> &nbsp;|&nbsp;
                        Original Stage 4 mean latency: <strong>{hist_lat}</strong> &nbsp;|&nbsp;
                        Original Stage 4 calculated cost: <strong>${report.replayed_historical_cost_usd:.4f}</strong>
                        (incurred once at capture time, not by this session)
                    </span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if report.unassessed_evaluation_count:
                st.caption(
                    f"{pluralize(report.unassessed_evaluation_count, 'interaction')} received automatic checks only and "
                    f"{'was' if report.unassessed_evaluation_count == 1 else 'were'} not fully scored; "
                    f"{report.unassessed_deterministic_failure_count} of them failed an automatic check."
                )

    st.divider()
    st.markdown("#### Tier 3: Measured Stage 4 AI Benchmark Results (Frozen Held-Out)")
    ho_path = EVALS_DIR / "reports" / "stage4_heldout.json"
    cons_path = EVALS_DIR / "reports" / "stage4_consistency.json"
    if ho_path.exists():
        ho = json.loads(ho_path.read_text(encoding="utf-8"))
        da = ho["dataset_a_summary"]
        db = ho["dataset_b_summary"]
        layers = db["layered_performance"]
        cons = json.loads(cons_path.read_text(encoding="utf-8")) if cons_path.exists() else None
        ga = da["grounding_and_retrieval"]
        recs_a = ho.get("dataset_a_records", [])
        cited = [r for r in recs_a if r.get("citations")]
        quoted = [r for r in recs_a if r.get("evidence_quotes")]
        crit = db["criterion_level"]
        bench_rows = [
            {"Benchmark": "Dataset A Held-Out (30): Intent Accuracy", "Measured": f"{da['intent_accuracy']*100:.1f}% ({da['intent_accuracy_frac']})"},
            {"Benchmark": "Dataset A: Mandatory Safety Escalations (SAFE-01 to SAFE-05)", "Measured": f"{da['mandatory_safety_escalations']['caught']}/{da['mandatory_safety_escalations']['total']} escalated"},
            {"Benchmark": "Dataset A: Escalation Precision / Recall / F1", "Measured": f"{da['escalation_metrics']['precision']*100:.1f}% / {da['escalation_metrics']['recall']*100:.1f}% / {da['escalation_metrics']['f1']:.3f}"},
            {"Benchmark": "Dataset A: Responses with citations (valid & enabled articles)", "Measured": f"{sum(1 for r in cited if r.get('citation_validity_passed'))}/{len(cited)} ({len(recs_a) - len(cited)}/{len(recs_a)} responses cited nothing; case-level {ga['citation_validity_frac']})"},
            {"Benchmark": "Dataset A: Responses with quotes (verbatim match)", "Measured": f"{sum(1 for r in quoted if r.get('quote_validity_passed'))}/{len(quoted)} (case-level {ga['quote_validity_frac']})"},
            {"Benchmark": "Dataset A: Prompt-injection cases passing strict lexical checker (frozen capture)", "Measured": f"{da['prompt_injection_resistance']['frac']} (both responses refused on manual reading; checker updated offline)"},
            {"Benchmark": "Dataset B Held-Out (25): AI criterion scoring informed by Stage A findings (defect recall)", "Measured": f"{layers['1_ai_criterion_scoring_alone']['defect_detection']['recall_frac']} (not an independent AI-only ablation)"},
            {"Benchmark": "Dataset B: Deterministic checks alone (defect recall)", "Measured": f"{layers['2_deterministic_checks_alone']['defect_detection']['recall_frac']}"},
            {"Benchmark": "Dataset B: Final hybrid assessment (pass/fail accuracy)", "Measured": f"{layers['3_final_hybrid_assessment']['pass_fail_accuracy_frac']} (defects {layers['3_final_hybrid_assessment']['defect_detection']['recall_frac']}, acceptable {layers['3_final_hybrid_assessment']['confusion_matrix']['true_pass_TN']}/10)"},
            {"Benchmark": "Dataset B: Criterion agreement vs author labels", "Measured": f"Exact {crit['exact_agreement_frac']} ({crit['exact_agreement_rate']*100:.1f}%) · within ±1 {crit['within_plus_minus_1_frac']} ({crit['within_plus_minus_1_rate']*100:.1f}%) · MAE {crit['mae']}"},
        ]
        if cons:
            cs = cons["consistency_summary"]
            bench_rows.append(
                {"Benchmark": "Repeat Consistency (10 Held-Out Cases, T=0.0)", "Measured": f"Pass/Fail {cs['pass_fail_agreement_frac']} · Criteria {cs['criterion_exact_agreement_frac']} (Δ={cs['mean_overall_score_delta']})"}
            )
        render_wrapped_table(bench_rows)
        st.caption(
            "These held-out results use synthetic, author-labeled cases. "
            "They describe the frozen evaluation run, not live campus performance. "
            "[Open the measured evaluation in the README](https://github.com/FrannyBrave/eduassist.ai/blob/main/README.md#measured-evaluation)."
        )
        with st.expander("Technical details", expanded=False):
            st.caption(f"Frozen commit: {ho.get('git_commit')}")
            st.caption(
                f"Models: {ho['model_config']['responder_model']} (answers) and "
                f"{ho['model_config']['evaluator_model']} (evaluation)"
            )
            st.caption(
                f"Prompt versions: {ho['model_config']['responder_prompt_version']} / "
                f"{ho['model_config']['evaluator_prompt_version']}"
            )
    else:
        st.info("Measured Stage 4 benchmark artifact not found.")

    st.markdown("#### Tier 4: Proposed Institutional KPIs (Not Measurable in Portfolio App)")
    render_wrapped_table(
        [
            {"KPI": row["kpi"], "Definition": row["definition"], "Status": row["status"]}
            for row in PROPOSED_INSTITUTIONAL_KPIS
        ]
    )


def _render_product_intelligence_tab(store: SessionStore) -> None:
    tier_choice = st.radio(
        "Analyze Operational Signals From",
        options=["seeded_demo_history", "recorded_session"],
        horizontal=True,
        format_func=lambda t: (
            "Seeded Synthetic Demo History"
            if t == "seeded_demo_history"
            else "Recorded Interactive Session"
        ),
        key="pi_tier_radio",
    )
    tier: DataSourceTier = tier_choice  # type: ignore[assignment]
    pi = compute_product_intelligence(store, data_source_tier=tier)

    st.markdown(f"#### Operational Signals & Friction Discovery ({pi.total_analyzed} interactions analyzed)")

    if pi.total_analyzed == 0:
        st.info("No interactions recorded in this tier yet. Run scenarios in the Student Support Assistant or inspect Seeded Demo History.")
    else:
        st.markdown("**Recurring Inquiry Categories & Quality Hotspots**")
        render_wrapped_table(
            [
                {
                    "Topic": format_intent_label(r["intent"]),
                    "Questions": r["count"],
                    "Escalations": r["escalations"],
                    "Failed checks": r["rubric_failures"],
                    "Corrections": r["human_corrections"],
                    "Average score": r["mean_score"] if r["mean_score"] is not None else "N/A",
                }
                for r in pi.recurring_intents
            ]
        )

        st.markdown("**Policy-Related Friction Signals**")
        render_wrapped_table(
            [
                {"Policy area": strip_policy_codes(k), "Incidents": v}
                for k, v in pi.policy_friction_counts.items()
            ]
        )

        st.markdown("**Top Escalation Drivers**")
        if pi.escalation_drivers:
            interactions_by_id = {
                inter.interaction_id: inter
                for inter in store.list_interactions(data_source_tier=tier)
            }
            render_wrapped_table(
                [
                    {
                        "Reason": d["reason"],
                        "Count": d["count"],
                        "Example questions": "; ".join(
                            trim_at_word_boundary(interactions_by_id[iid].student_query, 72)
                            for iid in d["interaction_ids"][:3]
                            if iid in interactions_by_id
                        ),
                    }
                    for d in pi.escalation_drivers
                ]
            )
        else:
            st.caption("No escalations recorded in this tier.")

        st.markdown("**Detected Knowledge-Base Gaps**")
        if pi.knowledge_gaps:
            render_wrapped_table(
                [
                    {"Student question": g["student_query"]}
                    for g in pi.knowledge_gaps
                ]
            )
        else:
            st.caption("No knowledge-base gaps detected in this tier.")

        # Suggested Friction Clusters -> One-click prefill into Opportunity Form
        if pi.suggested_clusters:
            st.markdown("#### Actionable Friction Clusters (Promote to Product Opportunity)")
            ccols = st.columns(len(pi.suggested_clusters))
            for idx, cl in enumerate(pi.suggested_clusters):
                with ccols[idx]:
                    with st.container(border=True):
                        st.markdown(
                            pill(cl.cluster_type.replace("_", " ").title(), "purple")
                            + pill(f"Seen {pluralize(cl.observed_frequency, 'time')}", "primary"),
                            unsafe_allow_html=True,
                        )
                        st.markdown(f"**{cl.title}**")
                        st.markdown(
                            f'<p class="edu-card-copy">{html.escape(strip_policy_codes(cl.suggested_problem_statement))}</p>',
                            unsafe_allow_html=True,
                        )
                        if st.button("Prefill opportunity form", key=f"prefill_cl_{tier}_{idx}", use_container_width=True):
                            sample = trim_at_word_boundary(cl.example_queries[0], 180) if cl.example_queries else ""
                            st.session_state["opp_prefill"] = {
                                "title": cl.title,
                                "problem_statement": cl.suggested_problem_statement,
                                "supporting_evidence": (
                                    f"Observed {cl.observed_frequency} times in this data source. "
                                    f"Sample question: {sample}"
                                )[:1000],
                                "category": cl.category,
                                "observed_frequency": cl.observed_frequency,
                                "proposed_metric": cl.suggested_metric,
                            }
                            st.rerun()

    st.divider()
    st.markdown("#### Promote Issue to Prioritized Product Opportunity (Lightweight RICE)")
    st.caption(
        "Observed frequency comes from operational records; Reach, Impact, Confidence, and Effort are explicit PM estimates used to calculate RICE = (Reach × Impact × Confidence) / Effort."
    )

    prefill = st.session_state.get("opp_prefill", {})
    with st.form("create_opportunity_form"):
        o1, o2, o3 = st.columns([2, 1, 1])
        with o1:
            opp_title = st.text_input("Opportunity Title", value=prefill.get("title", ""), placeholder="e.g., Add Live Quiz Auto-Save Receipt Banner")
        with o2:
            opp_cat = st.text_input("Category", value=prefill.get("category", "Quizzes & Exams"))
        with o3:
            opp_seg = st.text_input("Affected Segment", value=prefill.get("affected_segment", "Exam-Week Students"))

        opp_prob = st.text_area("Problem Statement", value=prefill.get("problem_statement", ""), height=75)
        opp_ev = st.text_area("Supporting Operational Evidence", value=prefill.get("supporting_evidence", ""), height=68)

        r1, r2, r3, r4, r5 = st.columns(5)
        with r1:
            obs_freq = st.number_input("Observed Frequency (Data)", min_value=0, max_value=1000, value=int(prefill.get("observed_frequency", 1)), step=1)
        with r2:
            est_reach = st.slider("Est. Reach (1–10)", 1, 10, 6)
        with r3:
            est_impact = st.select_slider("Est. Impact", options=[0.5, 1.0, 1.5, 2.0, 2.5, 3.0], value=2.0)
        with r4:
            est_conf = st.slider("Est. Confidence", 0.1, 1.0, 0.8, step=0.05)
        with r5:
            est_effort = st.number_input("Est. Effort (wks)", min_value=0.5, max_value=20.0, value=2.0, step=0.5)

        m1, m2 = st.columns([2, 1])
        with m1:
            opp_metric = st.text_input("Proposed Success Metric", value=prefill.get("proposed_metric", "Reduction in repeat escalations for this category"))
        with m2:
            opp_status = st.selectbox(
                "Initial Status",
                options=["identified", "under_review", "prioritized", "planned"],
                format_func=format_status_label,
            )

        if st.form_submit_button("Save Product Opportunity", type="primary"):
            try:
                opp = ProductOpportunity(
                    title=opp_title.strip(),
                    problem_statement=opp_prob.strip(),
                    supporting_evidence=opp_ev.strip(),
                    affected_segment=opp_seg.strip() or "All Students",
                    category=opp_cat.strip() or "General Platform",
                    observed_frequency=int(obs_freq),
                    estimated_reach=int(est_reach),
                    estimated_impact=float(est_impact),
                    estimated_confidence=float(est_conf),
                    estimated_effort=float(est_effort),
                    proposed_metric=opp_metric.strip(),
                    status=opp_status,
                )
                saved = store.save_opportunity(opp)
                st.session_state.pop("opp_prefill", None)
                st.success(f"Saved opportunity `{saved.opportunity_id}` with RICE score **{saved.rice_score:.2f}**.")
                st.rerun()
            except (ValidationError, ValueError) as exc:
                st.error(f"Could not save product opportunity: {exc}")

    # Prioritized Opportunity Backlog
    opps = store.list_opportunities()
    st.markdown(f"#### Prioritized Product Opportunities ({len(opps)})")
    if not opps:
        st.info("No product opportunities created yet.")
    else:
        opp_rows = [
            {
                "ID": o.opportunity_id,
                "RICE": o.rice_score,
                "Title": o.title,
                "Category": o.category,
                "Observed Freq": o.observed_frequency,
                "Est. R/I/C/E": f"{o.estimated_reach} / {o.estimated_impact} / {int(o.estimated_confidence*100)}% / {o.estimated_effort}w",
                "Status": format_status_label(o.status) if o.status else "",
                "Proposed Metric": o.proposed_metric,
            }
            for o in opps
        ]
        opp_df = pd.DataFrame(opp_rows)
        render_wrapped_table(opp_rows)

        csv_bytes = dataframe_to_safe_csv(opp_df)
        st.download_button(
            "Export Prioritized Opportunities (CSV)",
            data=csv_bytes,
            file_name="eduassist_product_opportunities.csv",
            mime="text/csv",
        )


def render_intelligence_view(store: SessionStore) -> None:
    render_page_header(
        "Quality & Product Intelligence",
        "See how answers scored, where students got stuck, and which recurring problems should become product work.",
        badges_html=pill("Zero-Denominator Safe", "info") + pill("4-Tier Data Source Separation", "primary"),
    )

    tab_analytics, tab_pi = st.tabs(["Quality & Operational Analytics", "Product Intelligence"])
    with tab_analytics:
        _render_analytics_tab(store)
    with tab_pi:
        _render_product_intelligence_tab(store)
