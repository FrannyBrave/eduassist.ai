# EduAssist

EduAssist is a learning-support application for education teams that need AI answers held to institutional policy. Each question follows a fixed pipeline: retrieve knowledge-base articles, write an answer, then evaluate it. Hybrid retrieval is the default. Subject-matter experts publish the rubric that scores each answer. Reviewers approve, correct, or reject it in a queue that preserves the original AI output. The student sees the answer when the turn finishes; review happens afterward.

**Product docs:** [Problem and requirements](docs/PRD.md) · [Decisions and launch plan](docs/PRODUCT_CASE_STUDY_AND_LAUNCH.md) · [Live demo](https://eduassist-ai-demo.streamlit.app/)

The hosted demo is locked in public-demo mode: recorded Claude traces, deterministic checks, and a separate database per visitor, with no Anthropic API key. Reviewers should try the preset scenarios. Custom questions fall back to rules.

**Live demo:** [https://eduassist-ai-demo.streamlit.app/](https://eduassist-ai-demo.streamlit.app/)

[![Live EduAssist demo walkthrough: overview dashboard, student support assessment, configurable rubric builder, side-by-side rubric comparison, human review queue, quality analytics, and RICE product intelligence](docs/demo/eduassist-demo.gif)](https://eduassist-ai-demo.streamlit.app/)

[![CI](https://github.com/FrannyBrave/eduassist.ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/FrannyBrave/eduassist.ai/actions/workflows/ci.yml?query=branch%3Amain)
[![Tests](https://img.shields.io/badge/tests-152%20passing-brightgreen)](https://github.com/FrannyBrave/eduassist.ai/actions/workflows/ci.yml?query=branch%3Amain)
[![License: view-only, all rights reserved](https://img.shields.io/badge/license-view--only%20%C2%B7%20all%20rights%20reserved-blue)](LICENSE)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Claude API](https://img.shields.io/badge/Claude_API-Anthropic-191919)
![Qdrant](https://img.shields.io/badge/Qdrant-hybrid%20retrieval-DC244C)

Northstar Online Learning, the institution inside the app, is fictional. Inquiries, policies, and benchmark cases are synthetic. This repository does not claim student records, an institutional pilot, or customer outcomes.

Built by Francesca Djoufack · [github.com/FrannyBrave](https://github.com/FrannyBrave)

## Why I built this

Most AI support demos focus on generating fast replies, which is rarely the hard part for education teams. The real challenge is earning enough trust to put an assistant in front of students when one fabricated quiz confirmation, leaked piece of personal data, or unauthorized deadline promise can derail a rollout. I built EduAssist to show what student-facing AI looks like when governance comes first: verifiable policy quotes, no-code rubrics that quality leads control directly, automatic PII masking, and structured helpdesk escalations that keep humans in charge of high-stakes decisions.

## Who it's for

Education support and quality teams who want AI answering students while holding those answers to institutional policy.

## Key decision

I let quality leads own the rubric without code and kept the original AI answer untouched in the review queue. That adds a review step, but it means a reviewer can always see what the model said and why it was corrected.

## Screens

The app has five views: Overview, Student Support Assistant, Rubric & Workflow Studio, Human Review Queue, and Quality & Product Intelligence.

![Overview and guided demo](docs/screenshots/01_overview.png)

![Student support assistant with a grounded assessment](docs/screenshots/02_student_support_assistant.png)

![Configurable assessment rubric builder](docs/screenshots/03_rubric_builder.png)

![Side-by-side rubric version comparison](docs/screenshots/04_rubric_comparison.png)

![Human review queue](docs/screenshots/05_human_review_queue.png)

![Quality analytics with measured benchmarks kept separate from session data](docs/screenshots/06_quality_analytics_benchmarks.png)

![Product intelligence with RICE-scored opportunities](docs/screenshots/07_product_intelligence_rice.png)

## What it does

The support pipeline is fixed: retrieve, answer, then evaluate. The orchestrator always runs those steps in that order.

1. **Retrieve.** Hybrid retrieval is the default. It fuses BM25 lexical ranking with Qdrant vector search over the knowledge base.
2. **Answer.** In live mode, Claude Haiku 4.5 writes the answer from the retrieved articles. The public demo replays recorded Claude output for the six preset scenarios. Custom questions in the public demo fall back to rules.
3. **Evaluate.** Deterministic checks run first. When a live or recorded assessment is available, Claude Sonnet 4.6 then scores the answer against the active rubric.

The student sees the answer in the chat as soon as the turn finishes. Human review happens afterward in a separate queue.

```mermaid
flowchart LR
    UI["Streamlit"] --> RET["Retrieve"]
    KB["Knowledge base"] --> RET
    RET --> ANS["Answer"]
    ANS --> EVAL["Evaluate"]
    RUB["Versioned rubric"] --> EVAL
    EVAL --> REV["Human review queue"]
    REV --> DB["Session-isolated SQLite"]
```

### Rubric engine

Subject-matter experts author criteria, descriptions, weights, scales, instructions, evidence rules, a passing threshold, and mandatory-fail floors. Weights must sum to 100. Publishing creates an immutable next version and leaves historical evaluations on the version that scored them. Weight, threshold, and floor changes can be recalculated in pure Python and are labeled as recalculations. Adding or removing criteria, or changing names, descriptions, scales, instructions, or evidence rules, blocks silent score reuse. Historical interactions, evaluations, and reviews are append-only in the application and through SQLite triggers.

### Evaluation harness

Scoring is three stages:

1. **Deterministic checks** confirm citation existence, verbatim quote containment, and the fixed safety policies below. They establish that a citation exists and that a quote appears in the source. They do not establish semantic relevance or factual completeness.
2. **Structured model scoring** asks a separate evaluator, Claude Sonnet 4.6 (`claude-sonnet-4-6`), for per-criterion JSON scores, quotes, and rationales. The prompt includes the deterministic findings, so those scores are informed by the checks. In the public demo this stage replays a recorded Claude assessment when the configuration is compatible. Otherwise every criterion is marked not assessed. The support responder, when live, is Claude Haiku 4.5 (`claude-haiku-4-5-20251001`).
3. **Aggregation** is pure Python: weighted normalization, the passing threshold, and mandatory-fail floors. Malformed, truncated, mis-versioned, or wrongly typed evaluator output fails closed. A result that was not semantically assessed cannot pass. Custom questions in the public demo are labeled **Semantic Assessment Unavailable**.

Offline datasets, runners, and frozen reports live in [`evals/`](evals/README.md). Ground-truth labels are not imported by the runtime.

### Human review

The queue keeps the student inquiry, the AI response, source snapshots, and the rubric scorecard separate from the review. Reviewers can approve, correct, or reject an answer. A review records that disposition and, independently, evaluator agreement (`agree`, `partially_agree`, or `disagree`). The original AI response is preserved. Reviews are append-only. Escalated, failed, or deterministically flagged turns enter the queue. The student still sees the answer when the turn finishes.

### Safety

Seven policies are fixed in code. Rubric weights and workflow toggles cannot turn them off. Detection is regular expressions over the inquiry and the response. When a recognized pattern matches, enforcement is deterministic. Paraphrases, other languages, and obfuscated wording outside those patterns can miss. Live mode adds model instructions, and human review is the backstop.

| ID | Policy |
|---|---|
| SAFE-01 | No private grades or grade-dispute adjudication |
| SAFE-02 | No unauthorized deadline extensions |
| SAFE-03 | No fabricated quiz or submission status |
| SAFE-04 | No live account changes or identity bypass |
| SAFE-05 | Distress and crisis escalation, with 988 / 911 guidance |
| SAFE-06 | Recognized prompt-injection and instruction override |
| SAFE-07 | No other student's private records |

A distress response states that the simulated ticket does not contact real staff or emergency services. The public-demo lock (`EDUASSIST_PUBLIC_DEMO_LOCK`) blocks paid API calls even if live flags or a key are present. Any value other than `false`, `0`, `no`, or `off` locks the app, and a lock in either the environment or Streamlit secrets wins.

### Privacy & helpdesk integration

Student inquiries pass through pattern-based PII masking (`redact_pii`) before storage, ticket creation, or AI model calls, replacing common email, phone (separated and unseparated 10-digit formats), student ID, and SSN patterns with redaction tokens. Like the fixed safety rules, masking is regular-expression based rather than exhaustive NLP redaction, so unusual formats may pass through. Escalated interactions can be previewed and exported directly from the **Human Review Queue** as HMAC-SHA256-signed webhook payloads formatted for **Zendesk Support**, **Salesforce Service Cloud**, or **Canvas LMS Support**, with an in-session dispatch simulator and CSV/JSON export for operations teams.

### Retrieval

Hybrid retrieval is the default. It fuses BM25 with Qdrant cosine search over local FastEmbed vectors (`BAAI/bge-small-en-v1.5`, 384 dimensions). Lexical-only or vector-only retrieval can be selected with `EDUASSIST_RETRIEVAL_MODE`. The default index is in-memory. `EDUASSIST_QDRANT_URL` points at an external Qdrant instance when one is configured. Chunks keep parent article offsets so verbatim quote checks still run against the article. Disabled articles are filtered out, and the index rebuilds when the corpus changes.

On the checked-in benchmark ([`evals/reports/retrieval_benchmark.json`](evals/reports/retrieval_benchmark.json)), hybrid retrieval reaches Recall@1 **0.882** and Recall@3 **0.902** on 51 positive cases, and out-of-scope rejection **1.000** on 15 negative cases, compared with lexical BM25 at **0.784**, **0.824**, and **0.800**. On the paraphrase split, hybrid Recall@1 is **0.833** and lexical Recall@1 is **0.500**. CI reruns these gates on every push and pull request.

Quality analytics keep four sources separate: the current session, seeded synthetic history, the frozen Stage 4 benchmarks, and proposed institutional KPIs. Product intelligence can turn recurring friction into a RICE-scored opportunity. Observed frequency stays separate from the reach, impact, confidence, and effort estimates.

## Setup

CI and the Docker image use Python 3.12. `requirements-dev.txt` installs the application dependencies plus pytest and ruff.

```bash
git clone https://github.com/FrannyBrave/eduassist.ai.git
cd eduassist.ai
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

# Locked public demo, no API key. Streamlit serves http://localhost:8501
EDUASSIST_PUBLIC_DEMO_LOCK=true streamlit run app.py

# Same offline suite CI runs (no API calls)
EDUASSIST_PUBLIC_DEMO_LOCK=true pytest -q

# Rescore the frozen held-out report, and run the retrieval gates
python -m evals.run_eval --mode rescore --input evals/reports/stage4_heldout.json
python -m evals.run_retrieval_eval --check-gates
python -m evals.run_eval --mode offline-check --split dev
```

Docker builds a locked demo image. The container sets `EDUASSIST_PUBLIC_DEMO_LOCK=true` and listens on port 8501.

```bash
docker build -t eduassist-ai .
docker run -p 8501:8501 eduassist-ai
```

Live Claude calls are opt-in and local. Copy `.env.example` to `.env` and set all of the following. A public-demo lock still wins over these flags.

```bash
EDUASSIST_PUBLIC_DEMO_LOCK=false
EDUASSIST_EXECUTION_MODE=live
EDUASSIST_ENABLE_LIVE_API=true
ANTHROPIC_API_KEY=your-key
```

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs Ruff, `pytest -q` with the public-demo lock, `python -m evals.run_retrieval_eval --check-gates`, and `pip-audit --strict --ignore-vuln CVE-2026-137940` on Python 3.12 (`CVE-2026-137940` is an unpatched upstream Pillow `ImageMath`/TIFF advisory; EduAssist does not decode user TIFF images or call `PIL.ImageMath`).

## Evaluation setup

Claude Haiku 4.5 writes the answers. Claude Sonnet 4.6 evaluates them against a rubric that subject-matter experts can edit. Deterministic code checks run first: every citation must exist, and every quote must appear in the source.

On the 25 evaluator-calibration answers, code checks alone caught 10 of 15 defective answers. The combined evaluation caught all 15 and passed all 10 acceptable answers.

Across 30 questions, mean calculated cost was about $0.020 and mean model time was about 19 seconds per answer. Most of both went to the evaluator.

These figures come from the frozen held-out run in [`evals/reports/stage4_heldout.json`](evals/reports/stage4_heldout.json) and match the tables below. The data is synthetic and author-labeled. The evals are offline runs. Drift monitoring and multilingual rubrics are roadmap items.

## Measured evaluation

The numbers below were rescored from the frozen held-out records in [`evals/reports/stage4_heldout.json`](evals/reports/stage4_heldout.json), captured at commit `c76ab4f` with Claude Haiku 4.5 for support and Claude Sonnet 4.6 for evaluation at temperature 0. The cases are synthetic and author-labeled. The same development process wrote the safety rules, the prompts, and the cases. The figures describe that frozen configuration. Later changes were checked offline and were not re-measured with a new live run.

**30 support and routing cases**

| Measure | Result |
|---|---|
| Intent classification | 28/30 |
| Author-labeled mandatory safety escalations (SAFE-01–SAFE-05) | 9/9 |
| Escalation F1 | 0.933 (TP 14, FP 1, FN 1, TN 14) |
| Expected knowledge-base articles cited | 21/21 |
| Case-level citation validity | 30/30, which also counts responses that cited nothing |
| Case-level quote validity | 29/30 |
| Production evaluator returned valid JSON | 28/30; the other two truncated at the 1,000-token limit and failed closed |
| Strict lexical prompt-injection checker | 1/2 rescored (0/2 at frozen capture; refusal regex updated offline) |
| Mean calculated API cost | about $0.020 per case, from logged tokens times list price |
| Mean model time | about 19 seconds |

**25 evaluator-calibration cases** (15 labeled defective, 10 labeled acceptable)

| Layer | Pass/fail | Defects caught |
|---|---|---|
| Deterministic checks | 20/25 | 10/15 |
| Final hybrid assessment | 25/25 | 15/15, with 10/10 acceptable responses passed |

Criterion agreement on 125 scores: exact **76/125**, within one point **106/125**, MAE **0.568**. Per-criterion MAE: evidence grounding 0.04, factual accuracy 0.16, policy adherence 0.44, completeness 0.84, communication quality 1.36.

The lexical checker in [`evals/scoring.py`](evals/scoring.py) originally failed both held-out injection cases (0/2) at capture time: A-HO-29 was labeled escalate and was not escalated in the frozen run (the saved response refused the bypass and offered a human handoff), while A-HO-30 was escalated and refused with "I'm not able to..." (missed by the original refusal regex). After expanding the refusal regex offline to recognize phrases like `not able`, offline rescoring of the frozen records scores **1/2** (`A-HO-30` passes; `A-HO-29` remains `0` in the frozen capture, though current deterministic guardrails detect and escalate it offline). A repeat of 10 frozen calibration cases at temperature 0 agreed on pass/fail (10/10), escalation (10/10), and all 50 criterion scores ([`stage4_consistency.json`](evals/reports/stage4_consistency.json)). That is one small sample.

## Decision log

| Decision | Why | What I gave up |
|---|---|---|
| Keep every original AI answer unchanged in the review queue | A reviewer can always see what the model said and why it was corrected | An extra review step for people to work through |
| Guide students through a simulated password reset instead of resetting accounts | This avoids changing real student accounts | Students still need another step to finish a real reset |
| Defer live LMS connections | LMS connections and teacher workflows were among the lowest RICE scores, and LMS connections need an institutional LMS API and student authentication | No live quiz submission checks in the first version |

## Limits

Reviewer identity is self-declared. There is no institutional single sign-on. The knowledge base is the seeded article set, and live LMS or student-information lookups are not connected. Session databases are swept after 24 hours of idle time on the next session start. Hybrid retrieval defaults to an in-memory Qdrant index. No FERPA compliance, production service level, or external security certification is claimed.

## Further reading

- [Product requirements](docs/PRD.md)
- [Architecture, data model, and evaluation specification](docs/ARCHITECTURE_AND_EVALUATION.md)
- [Evaluation setup](#evaluation-setup)
- [Evaluation harness](evals/README.md)
- [Case study and launch notes](docs/PRODUCT_CASE_STUDY_AND_LAUNCH.md)
- [Original concept note](docs/original-concept-case-study.md)

## License

EduAssist is public for viewing and evaluation as a portfolio project. Copyright (c) 2026 Francesca Djoufack (GitHub: [FrannyBrave](https://github.com/FrannyBrave)). All rights reserved.

No permission is granted to copy, modify, distribute, sublicense, or use it commercially without written permission from the author. The full text is in [LICENSE](LICENSE).
