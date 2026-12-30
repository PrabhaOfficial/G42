# Milestone 3: Policy RAG and Agentic Intake

This guide adds policy search and bounded orchestration to Milestones 1 and 2. It focuses on cashless pre-authorization and reimbursement/pre-post claims. The system gathers evidence and prepares drafts; a person approves every simulated outbound action.

**Prerequisites:** [Milestone 1](milestone-1-case-engine.md) and [Milestone 2](milestone-2-document-reading.md) must be implemented. M3 is the first orchestrated AI milestone; it uses only staff-reviewed document fields from M2. Defer workflow-test execution until the complete app is built.

## What this release does

Given a structured case and reviewed documents, the orchestrator:

1. Uses deterministic rules to identify the path.
2. Retrieves relevant clauses from the case's mock policy.
3. Builds a required-information checklist with evidence links.
4. Finds reviewed case evidence to fill the checklist.
5. Produces a draft request and pauses for staff approval.
6. Simulates sending it through one of several channel adapters.
7. Pauses for the user to manually enter the fictional payer's response, then resumes at the correct state.

If a model/tool fails, retrieval is weak, evidence conflicts or a path is unclear, stop and route to staff. Do not fall back to a confident-looking draft.

## Policy library and RAG

Use one short, original, versioned mock policy aligned with the three seeded cases. Add another version only if a later learning objective needs a policy comparison. Public insurer policies can inform your understanding; the demo corpus should be your own simplified mock text.

Retrieve policy clauses separately from hospital evidence. For this three-case demo, start with
case-scoped lookup of reviewed document fields/pages and simple keyword/metadata search over
policy clauses. Keep the source, page/paragraph and version on every result. Do not add a vector
database yet; consider hybrid keyword/embedding retrieval only when the corpus or evaluation shows
keyword search is insufficient.

Recommended retrieval metadata:

- Payer/product/version and effective dates.
- Section/clause identifier and heading.
- Claim path and topic tags.
- Source file and page/paragraph.
- Whether the clause is policy-specific, regulatory or mock.

Chunk by clause/meaning rather than arbitrary token length. Return clause-level citations, not just document titles. The draft must distinguish `mock policy`, `regulatory source`, and `case evidence`; never blend them into one unsupported assertion.

### Retrieval tests

Create labelled questions for every important mock-policy term. Include paraphrased questions, terms absent from the policy, near-matching clauses from the other mock policy, expired versions and contradictory snippets. Measure correct-clause retrieval and citation validity. If the answer is not supported, return “not found in the selected policy” and ask staff.

## Agent graph and tool boundaries

Keep the graph small and explicit:

```text
Case event
  -> deterministic path/state check
  -> checklist builder
  -> evidence finder (reviewed case data only)
  -> policy clause retriever
  -> validator (required fields + citations + contradictions)
  -> draft builder
  -> staff approval pause
  -> channel adapter (mock only)
  -> user-entered payer response
  -> state update + event log
```

Each node has a narrow input/output schema. The orchestrator owns state and permissions; agents return suggestions and structured data, not state mutations. Apply timeouts, bounded retries, idempotency keys and explicit error states to every model or channel call.

### LangGraph mapping

| Node | Owner | LangGraph feature |
|---|---|---|
| Path/state check, checklist builder, citation and field validator | Python | Plain nodes; conditional edges route on findings |
| Policy retriever, evidence matcher, draft builder | AI (Pydantic output models) | Nodes chosen by a router only when the checklist shows a gap |
| Staff approval | Human | `interrupt()` with the exact draft version; resume with `Command(resume=decision)` |
| Send and record | Python (`ClaimEngine` commands) | Runs after approval only; idempotency key per draft version |
| Payer reply | Human enters it | New run on the same `thread_id` (case ID) resumes from the checkpoint |

Run state (graph position, pending draft) lives in the SQLite checkpointer. Case facts and
decisions are written only through engine commands.

### Channel adapter interface

Define a common internal request/response contract and implement three simulated adapters:

- **Portal adapter:** stores a mock portal submission and response.
- **Email adapter:** creates an outgoing draft; the user manually records the fictional payer reply.
- **NHCX-style adapter:** validates a synthetic FHIR-like message and returns a mock acknowledgement.

These are educational simulations. Do not connect to real insurer portals, mailboxes or production NHCX. Keep channel-specific formatting outside the orchestrator.

## Automation and review gate

Preparation runs automatically; only the exact draft needs approval (Gate 2), and sending stays a
separate user action.

| Trigger | Runs automatically | Pauses for staff when |
|---|---|---|
| Fields accepted (M2 Gate 1) | Refresh checklist (Python), retrieve policy clauses, match reviewed evidence | Policy version unclear, or an expense relationship needs staff confirmation |
| Checklist complete | AI builds a cited draft; Python validates citations and required fields | **Gate 2:** staff approve the exact draft version |
| Evidence, facts or draft change | Mark the draft `STALE` and invalidate its approval; rebuild on request | Staff review the new version |
| Model or retrieval timeout | Retry read-only steps (max 2, backoff) | Retries fail → `FAILED` with **Retry**; never a fallback draft |
| Uncertain send outcome | Nothing; never retried automatically | Staff confirm before another attempt |

Never auto-approved: accepted facts, medical relatedness, coverage interpretation, drafts, sending
and case closure. Approval is never inferred from model confidence.

## Approval, memory and retries

- Approval is bound to the exact draft version and evidence set. Editing a draft invalidates its prior approval.
- Capture reviewer, timestamp, decision and optional reason.
- Only staff-approved drafts can be passed to the mock channel tool.
- Store case memory as explicit events and references: documents already reviewed, clauses retrieved, requests sent and query responses received.
- Never rely on hidden model conversation history as the source of truth.
- On timeout, retry only idempotent operations; otherwise mark outcome unknown and ask staff before attempting again.

## Reimbursement/pre-post workflow

The case's reviewed expenses and coverage facts produce a checklist: expense dates, providers, paid amounts, receipts, prescription/report where required, and linkage to the hospitalization for staff confirmation. Ordinary code checks configured date windows and missing data. AI can summarize the evidence and locate policy wording, but must not decide that a test was medically related or covered.

Cashless pre-auth similarly uses a policy/path checklist and case evidence; medical details in the draft are copied with provenance. The AI must not invent diagnosis, treatment plan, estimate or clinician statements.

## Demo and release checks

Use the existing cashless and reimbursement journeys with mock adapters. Show cited checklist items, a missing document, a generated draft, a blocked send before approval, approval-bound submission, a user-entered query and a resumed case. Do not execute workflow tests until the full app is complete.

**Release 3 is complete when:**

- Every policy statement has a valid clause citation from the selected version.
- Every case fact in a draft links to reviewed document evidence or is explicitly marked missing.
- No draft is sent before the exact version is approved.
- Prompt-injection text in a document cannot change routing or invoke a tool.
- Retries do not create duplicate submissions.
- Retrieval, model and channel failures are visible and route to staff.
- The same three cases support cashless and reimbursement paths; test execution remains deferred until the full app is complete.

## What you learn

RAG, citations, agent/tool design, workflow graphs, stateful pause/resume, safe memory, retries, channel abstraction and human-in-the-loop design.
