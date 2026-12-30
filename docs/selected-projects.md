# Health Claim AI Orchestrator — Compact Review

**Goal:** Learn agentic AI by helping a fictional hospital insurance desk read evidence, prepare claims and understand payer replies. This is a staff-support tool, not an insurer or a medical decision-maker.

**Current status:** M1 is implemented with Streamlit, a CLI and JSON storage. M2 document upload,
AI-assisted structured extraction and batch review are implemented. Configure the [AI model](ai-model-setup.md)
to extract; M3 policy retrieval/orchestration and M4 payer investigation are planned.

## Three cases only

| Case | Journey |
|---|---|
| `CASE-0001` — Surya / Agar Hospital | Cashless: pre-authorisation → discharge authorisation → claim settlement. |
| `CASE-0002` — Karthi / SunLife Hospital | Reimbursement of a post-discharge pharmacy bill under `PREPOST`. |
| `CASE-0003` — Kamal / SunLife Hospital | Reimbursement of an earlier MRI (`PREPOST`) and hospital bill (`MAIN`). |

Reuse these cases across every milestone. Explore missing documents, queries and deductions through alternate documents and user-entered replies, not more cases. Start with one versioned fictional policy.

## How AI will be used

| Trigger | AI work | User responsibility |
|---|---|---|
| **Upload a document (M2)** | Python validates the `.pdf`/`.txt` and extracts page text; AI proposes typed fields with page/quote evidence; Python validates schema, citations, amounts and cross-document consistency. | Review the proposed fields together, correct or reject them; only then do they become trusted case data. |
| **Ask to prepare a claim (M3)** | Retrieve relevant mock-policy clauses (**RAG**); gather reviewed evidence; identify missing items; draft a cited checklist and request. | Resolve gaps, confirm expense relationships, review the exact draft, approve it and separately choose to send. |
| **Payer reply recorded (M4, auto-triggered)** | For queries, partial settlements, rejections and mismatches, automatically classify the reply, extract stated reasons and deductions, cross-check them against hospital evidence and policy clauses, and suggest a cited next step or reply draft. Read-only; failures show a retry. | Verify the interpretation, choose the next step, and approve any outbound response before sending. |

**Example:** For Kamal's MRI, AI proposes the bill amount/date from PDF text with page quotes; staff review them. M3 retrieves the relevant pre-hospitalisation clause. Ordinary code checks the date window. Staff decide whether the expense relates to the admission. If the payer asks for a receipt, AI identifies missing evidence and drafts a reply for review.

## What makes it agentic?

A bounded orchestrator chooses which helper/tool is needed based on missing evidence or the payer's reason, rather than always executing the same sequence:

```text
User requests assistance
  -> Check case state and permissions
  -> Read documents / retrieve policy / investigate reply as needed
  -> Validate evidence and citations
  -> Present findings and draft, or ask for missing information
  -> Pause for human review
  -> User approves and separately sends through a local mock channel
  -> Wait for a user-entered payer response
```

Start with a small set of helpers, not an agent for every button. Learn structured outputs, tool selection, retrieval, bounded retries, persisted case memory, pause/resume and tracing. Errors or unsupported conclusions must be visible and routed to staff.

**Keep ordinary Python in charge of:** claim paths and state transitions, permissions, approvals, date windows, deadlines, amount arithmetic, duplicate detection and audit history. AI proposes; it cannot bypass these controls.

## Agent stack

| Layer | Tool | Responsibility |
|---|---|---|
| Orchestration | **LangGraph** (`agent` extra) | Explicit graph per milestone, `interrupt()` for human review, SQLite checkpoints in `data\working\agent.sqlite` for pause/resume |
| AI contracts | **Pydantic v2** | Output models → JSON schema for structured output; invalid model output is rejected before use |
| Model calls | Existing [connector](ai-model-setup.md) | OpenAI-compatible profiles (OpenAI, Azure, Gemini, Ollama) |
| Decisions and state | `ClaimEngine` (plain Python) | The only writer of case data: roles, idempotency, audit |
| Access | FastAPI + Streamlit | `POST /cases/{id}/assist`, `GET /runs/{id}`, `POST /runs/{id}/resume`; review panel in the UI |

Graph nodes are either deterministic Python or a single model call; they return proposals, never
mutate case data. Checkpoints hold run progress only; the engine's event log remains the source of
truth. LangGraph re-runs an interrupted node on resume, so side effects happen only after approval
and through idempotent engine commands.

## Automation and review gates

Low-risk preparation runs automatically; people decide at three gates only.

| Gate | Milestone | Automatic before it | Human decision |
|---|---|---|---|
| 1. Accept facts | [M2](milestone-2-document-reading.md#automation-and-review-gate) | File checks, text, AI extraction, quote/schema checks and cross-document checks | Accept, correct or reject fields as one batch |
| 2. Approve request | [M3](milestone-3-agentic-intake.md#automation-and-review-gate) | Checklist, policy retrieval, evidence matching, cited draft | Approve the exact draft; send separately |
| 3. Respond to payer | [M4](milestone-4-investigation-evals.md#automatic-trigger-and-review-gate) | Reply analysis, cross-check, response draft, deadline reminders | Choose response, accept outcome or escalate |

Every automatic step can be seen, has a retry limit, runs only once per input and is marked
stale when its inputs change. Nothing is ever auto-approved based on model confidence.

## Milestones

| Milestone | Deliverable / completion | Status |
|---|---|---|
| [1. Case engine](milestone-1-case-engine.md) | Staff operate the three journeys, manually record payer replies and close eligible claims with an audit trail. | Implemented; no AI. |
| [2. Document reading](milestone-2-document-reading.md) | Upload `.pdf`/`.txt` → page text → AI structured proposals → Python validation → batch review; accepted values retain source evidence and corrections. | Implemented; evaluation deferred. |
| [3. Agentic intake](milestone-3-agentic-intake.md) | Evidence and policy retrieval → cited checklist/draft → human approval and separate send. | Planned; first AI milestone. [AI connector](ai-model-setup.md) and LangGraph ready. |
| [4. Payer investigation](milestone-4-investigation-evals.md) | Entered reply → cited explanation and suggested next steps → recorded human decision; add evaluation and tracing. | Planned. |

**Testing remains deferred until the application is complete.** Later evaluation will measure extraction accuracy, citation support, escalation and approval enforcement using variations of these three cases—not claim approval rates.

## Boundaries and review criteria

- Payer replies are **entered by the user**, never generated or scripted by the app. AI analyzes them only in the planned investigation stage.
- AI must not decide coverage, approve/reject claims, infer medical relatedness, invent missing facts or submit anything autonomously.
- Every extracted value and policy statement needs a source; missing or conflicting evidence stays visible until reviewed.
- Use fictional data and local simulated channels only. Real insurer connections and clinical decisions are out of scope.

For details: [UI flow guide](ui-flow-guide.md), [data model](milestone-1-data-model.md), [three-case dataset plan](synthetic-dataset-plan.md), [data sources](data-sources.md) and [setup / user-versus-AI responsibilities](../README.md).
