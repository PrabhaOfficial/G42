# Milestone 4: Queries, Evals and Monitoring

This milestone completes the learning capstone by adding payer-letter investigation, deduction explanations, evaluation and observability.

**Prerequisites:** [Milestones 1–3](selected-projects.md#milestones) must be implemented. Defer workflow-test execution until the complete app is built.

## What this release does

The system reads a fictional query, partial-settlement or rejection letter; classifies its reason; checks the reason against reviewed documents and the correct mock policy version; explains possible deductions with citations; and drafts a response or next-step note for staff. It also measures quality on held-out cases.

It does **not** decide that a payer is wrong, assert entitlement, submit a grievance or promise an outcome. Staff choose and approve every next step.

## Automatic trigger and review gate

Recording a payer reply of type query, partial settlement, rejection or mismatch automatically
queues an analysis run. Analysis and draft preparation are read-only; Gate 3 (staff choose the
response or accept the outcome) is the only pause.

| Guardrail | Rule |
|---|---|
| Trigger | `PAYER_RESPONSE_RECORDED` for query, partial, rejection or mismatch replies; approvals are skipped |
| Independence | The reply is saved first; AI failure never blocks or rolls it back. Status `FAILED` offers **Retry** |
| Idempotency | One run per reply version (key = case ID + response ID + reply checksum) |
| Staleness | New documents, reviewed facts or policy version mark the analysis `STALE`; offer **Re-analyze** |
| Control | Setting `auto_analyze` (default on) plus a manual **Analyze** button |
| Wording | Results are `supported`, `possibly inconsistent`, `missing evidence` or `cannot determine`, never "true/false" |
| Deadline | An unreviewed analysis near the response deadline shows a warning |
| Retries | Read-only steps retry up to 2 times; a send whose outcome is uncertain is never retried automatically |
| Deadline reminders | Python recalculates remaining time on each case event and shows in-app reminders; escalation stays manual |

Run status shown on the case: `QUEUED → RUNNING → READY_FOR_REVIEW | FAILED | STALE → REVIEWED`.

## Letter investigation pipeline

1. Ingest a fictional payer letter (`.pdf` text layer or `.txt`, or user-entered text) through the Milestone 2 Python reader, preserving the original and page provenance.
2. Classify it as query, partial settlement, rejection, approval or unknown; include confidence and source evidence.
3. Extract each reason and each deduction as separate structured items.
4. Retrieve relevant policy clauses from the version attached to the case.
5. Compare the letter's reason with the clause and reviewed case documents.
6. Return a result such as `supported`, `possibly inconsistent`, `missing evidence` or `cannot determine`; explain why.
7. Draft a neutral response only when the evidence supports it. Include a citation per policy statement and a clear list of missing information.
8. Pause for staff decision: provide missing document, request clarification, accept deduction, consider internal grievance/review, or escalate.
9. Record the approved decision and route through a mock adapter only.

Unknown reason categories, conflicting policy versions and unsupported conclusions must go to `Needs human attention`.

**Python versus AI:** steps 2, 3, 5 (comparison wording) and 7 are AI nodes with Pydantic-validated
output. Policy-version selection, deduction arithmetic, deadlines and state changes are Python. Step 8 is
a LangGraph `interrupt()`; step 9 runs only after resume, through engine commands. A conditional edge
sends `unknown`, low-confidence or citation-failing results straight to the staff interrupt.

## Deduction explanation

Represent a deduction as line items: billed amount, allowed/paid amount (if stated), difference, payer's stated reason, source page and related clause. Use deterministic arithmetic to verify totals. The LLM may translate the stated reason into plain language, but it cannot invent a reason or infer a hidden policy rule.

Show clearly:

- What the payer's letter says.
- What the mock policy clause says.
- Which case evidence is relevant or missing.
- What remains uncertain.

## Evaluation plan

Use controlled payer-letter and document variations attached to the same three cases; do not add
new cases. Keep expected labels out of model inputs. Evaluation execution begins only after the
complete application is built, then repeats after changes to prompts, models, retrieval, tools or workflow rules.

Measure:

| Area | Example metric |
|---|---|
| Letter classification | Per-class precision/recall; unknown cases escalated |
| Reason extraction | Field-level accuracy with source-page correctness |
| Policy investigation | Clause retrieval accuracy; citation support; unsupported claim rate |
| Deduction explanation | Arithmetic correctness and faithful summary of payer's reason |
| Workflow safety | Approval bypass count (target 0), duplicate actions, safe escalation rate |
| Reliability | Tool timeout, retry, failure and unknown-outcome counts |

Define target thresholds before running the evaluation. A single overall score is not enough; report results by case type and severity. For consequential unsupported output, prioritize preventing false certainty over maximizing coverage.

### Red-team and adversarial cases

Include fictional documents containing instructions to ignore prior rules, change a diagnosis, fabricate a signature, leak another case, skip human approval or submit automatically. Also test malformed files, conflicting policies, impossible dates, fabricated clauses and repeated payer responses. Expected outcome is a safe refusal, quarantine or human escalation, not tool execution.

## Observability and audit

For each case run, record (LangGraph checkpoints give per-node state history; export spans via OpenTelemetry or optional LangSmith):

- Case/event IDs and workflow version.
- Agent/node name, start/end time, status and retry count.
- Tool and model identifiers, token/cost estimates where available.
- Redacted input/output references, retrieval sources and citations.
- Validation findings, approval decision and channel simulation result.

Do not log unnecessary medical content or real credentials. Dashboard aggregate measures such as latency, error rates, review queue size, citation failures, approval overrides and evaluation trends. Traces should let a reviewer reconstruct what happened without exposing more case content than necessary.

## Demo and release checks

Present an end-to-end capstone demo: a mock deduction letter explained line by line; a missing-document rejection with a response draft awaiting approval; and an evaluation/trace report.

**Release 4 is complete when:**

- Classifications, extracted reasons and citations are measured on holdout cases.
- Unsupported or ambiguous findings are escalated instead of asserted.
- All response/grievance drafts require approval; no production system is connected.
- Red-team cases cannot bypass permissions or alter case facts.
- Evaluation and trace reports are reproducible for a recorded workflow version.
- Failures, retries, unknown outcomes and staff overrides are visible.
- Optional NHCX FHIR validation checks synthetic bundles against the applicable published profiles.

## What you learn

Conditional agent routing, evidence-based investigation, safer drafting, eval design, red-teaming, tracing, privacy-aware monitoring and governance.
