# Healthcare Agent Orchestrator Lab

A self-learning project for exploring agentic AI, tool use, and workflow orchestration through a simulated healthcare operations use case.

## Starting direction

The capstone is an **India-focused Health Claim Evidence & Authorization Orchestrator** for private/retail and group health insurance. Learning and implementation are deliberately limited to **three fictional journeys**, reused throughout the milestones:

- `CASE-0001`: Surya at Agar Hospital — cashless admission, authorisation and settlement.
- `CASE-0002`: Karthi at SunLife Hospital — post-discharge pharmacy reimbursement.
- `CASE-0003`: Kamal at SunLife Hospital — MRI before admission and hospital bill, split across `PREPOST` and `MAIN`.

All data and payer interactions are fictional. Use variations in the documents and user-entered payer replies to learn different paths; do not expand the case count as a shortcut to coverage. See the [project guide](docs/selected-projects.md) for domain context and learning stages.

## Learning goals

- Understand healthcare workflows, stakeholders, handoffs, and common sources of delay.
- Build up from deterministic workflows to LLM-assisted tools and bounded agents.
- Learn orchestration: state, routing, tool permissions, retries, timeouts, and human approvals.
- Practice evaluation, observability, privacy-aware design, and failure handling.
- Keep all early exercises synthetic and simulated; do not use patient data or connect to live care systems.

## Project layout

```text
docs/
  selected-projects.md         Capstone workflow and learning stages
  data-sources.md              Current public sources, access notes and limitations
  synthetic-dataset-plan.md    Three fictional cases, controlled variations and evaluation labels
  milestone-1-case-engine.md   Deterministic workflow, state and deadline clocks
  ui-flow-guide.md             Step-by-step browser guide: roles, actions and case flows
  milestone-1-data-model.md    Milestone 1 data model (for review)
  ai-model-setup.md            AI connector settings: Ollama, OpenAI, Azure OpenAI, Gemini
  milestone-2-document-reading.md
                               Document extraction, validation and staff review
  milestone-3-agentic-intake.md
                               Policy RAG, orchestration and claim preparation
  milestone-4-investigation-evals.md
                               Queries, deductions, evaluations and monitoring
```

**Milestones 1 and 2 are implemented in Python 3.11+ with a CLI and an optional Streamlit browser UI.**
It includes JSON storage, three fictional cases, staff approval gates, manually entered payer
responses, deadline tracking and replayable case history. The app does not generate payer replies.
The code is a layered package in `src\claims`
(`domain`, `application`, `infrastructure`, `api`, `cli`, `ui`). The Streamlit UI talks to a
local FastAPI service over HTTP; the CLI calls the engine directly. See
[implementation architecture](docs/milestone-1-case-engine.md#implementation-architecture).

```text
pyproject.toml   Packaging, `claims-lab`, `claims-api` and `claims-ui` scripts, ruff + mypy config
src/claims/      domain/ (rules) · application/ (engine) · infrastructure/ (JSON, AI connector)
                 api/ (FastAPI) · cli/ · ui/ (Streamlit, HTTP client of api/)
config/          ai.example.toml template; your ai.toml copy is git-ignored
tests/           Playwright walkthrough (execution deferred until app completion)
data/mock/       Static source-of-truth cases and synthetic M2 document examples
data/working/    Mutable working copy (git-ignored)
```

## Run Milestone 1

One-time setup in PowerShell from this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,ui]"
```

### Browser UI

With the venv active:

```powershell
python -m claims.ui
```

This starts two local processes: the FastAPI service at **http://127.0.0.1:8000** (interactive
API docs at `/docs`) and the UI at **http://127.0.0.1:8501**. `claims-ui` is an equivalent command.
Use `--api-port` to move the API, or run it yourself with `python -m claims.api` (`claims-api`)
and start the UI with `--api-url http://127.0.0.1:8000` (or set `CLAIMS_API_URL`). The compact light UI has
tighter spacing, smaller summary cards and scrollable history tables, with a case sidebar and
Overview, Requests, Expenses, Documents and History tabs. For each sent request, a user
transcribes the fictional payer's response in Requests; the app never supplies a scripted reply.
Forms post commands to the API, which runs the same engine as the CLI; approval and sending remain separate actions.
Request types are filtered by the selected claim and its stage, with immediate explanations
and warnings for missing prerequisites or an existing active request.
Actions outside the selected demo actor's permissions are hidden; readable case information remains available.
First launch loads mock data only if needed; existing working data is preserved.

Times display in IST and amounts in INR; persistence remains UTC and integer paise. The default
demo clock stays at the selected case's last event. Select **Custom IST** to advance it.
The **Working data** panel requires confirmation before resetting. This is a local-only demo
without authentication (the actor picker only simulates roles); both servers bind to loopback and
usage telemetry is off. `Ctrl+C` stops both. Use `--port 8502` if the default UI port is already in use.

If PowerShell activation is blocked, use `.\.venv\Scripts\python.exe -m claims.ui` directly.
See the [UI flow guide](docs/ui-flow-guide.md) for players, roles and the exact practice values,
and the [UI walkthrough](docs/milestone-1-case-engine.md#browser-ui-walkthrough).

### CLI and development

The CLI works without Streamlit or FastAPI; install `".[dev]"` instead if you do not need the UI
(`".[api]"` installs only the API service). Milestones 2–4 add `".[agent]"` (LangGraph, Pydantic v2):
`python -m pip install -e ".[dev,ui,agent]"`.

```powershell
python -m claims init
python -m claims list
python -m claims show CASE-0001
```

**Testing is deferred until the application is complete.** Do not run the Playwright walkthrough
or other workflow tests during the current build; the existing walkthrough is retained for later
visual validation and may need updating as the app evolves.

`data\mock` holds the static fixtures. `data\working` holds mutable application data.
Normal initialization preserves changes; a fresh practice run requires an explicit reset:

```powershell
python -m claims init --reset --yes
```

See the [storage guide](data/README.md) and the [Milestone 1 walkthrough](docs/milestone-1-case-engine.md).
Use `python -m claims --help` for commands. The fixture clocks are in March/April 2026;
use `--now` for reproducible practice, or omit it to use the current UTC clock.

### AI model setup

Copy `config\ai.example.toml` to `config\ai.toml`, then choose a profile: Ollama, OpenAI, Azure OpenAI
or Gemini. Keys stay in environment variables. Confirm with `python -m claims ai-config` and
`python -m claims ai-check`. See [AI model setup](docs/ai-model-setup.md).

## Who does what, and when

**Current status:** Milestone 1 has deterministic rules and no AI. M2 supports AI-assisted
document extraction with human review when a model profile is configured. M3–M4 are planned.
A workflow is complete only when its stated human review/approval is recorded, not merely when an
AI suggestion is produced.

| Stage | Trigger | What the user does | What the system / AI does | Completion |
|---|---|---|---|---|
| **M1 — Case engine (implemented, no AI)** | User selects a case or submits a form/CLI command. | Review and correct fictional case facts; record document metadata; review each expense; draft, inspect and approve requests; explicitly send them; manually transcribe the actual fictional payer reply (type, amount, reason and reference); review outcomes and close claims. | Deterministic rules validate state, amounts, dates, prerequisites and permissions; calculate deadlines; record events and audit history. No payer response is generated. | The needed claim requests have user-entered replies; claims are settled, rejected or otherwise resolved; the user closes eligible claims and replay verifies the recorded state. |
| **M2 — Document reading (implemented)** | User uploads a fictional text-layer `.pdf` or `.txt` document. | Review the proposed field batch against source pages; correct or reject; decide expense/medical relationships. | Python validates/stores the file and extracts page text; AI returns structured candidate fields with exact page/quote evidence; Python validates schema, citations, amounts and cross-document consistency. No OCR in M2. | Required fields are reviewed and accepted or explicitly left unknown/escalated, with source and reviewer history retained. |
| **M3 — Agentic intake (planned)** | User asks to prepare a cashless or reimbursement request after reviewing case facts and documents. | Review the evidence checklist and policy citations; resolve missing facts; edit and explicitly approve the exact draft; choose whether to send it. | Bounded agents retrieve the selected mock-policy clauses, assemble an evidence-linked checklist and propose a request draft. They pause at human approval and never send autonomously. | Checklist gaps are resolved or escalated, and the user approves and separately sends the intended draft. |
| **M4 — Payer investigation (planned)** | User enters/transcribes a payer query, partial settlement, rejection or mismatch; analysis starts automatically (read-only, retry on failure, re-run when stale). | Verify the captured response/letter; inspect cited policy and case evidence; choose, edit or reject a suggested next step; approve any outbound draft. | AI classifies the response, extracts stated reasons/deductions, compares them with reviewed evidence and mock-policy clauses, then suggests a cited next step. It does not decide coverage or determine that the payer is wrong. | The user verifies the explanation and records a decision; any consequential outbound response is separately approved and sent by the user. |

**Human approval boundary:** AI (M2–M4) may extract, retrieve, compare, summarize and draft. It must not decide
coverage or medical relatedness, alter trusted case data without review, contact a payer, or submit
anything autonomously. Only the three seeded journeys are in scope across all milestones; create
behavioral variety with alternate synthetic documents and manually entered replies. Tests and
end-to-end workflow execution are paused until the application is complete.

## Safety boundary

The learning system is an educational operations prototype. It must not diagnose, recommend treatment, change medication, or make decisions that affect care. Use synthetic data and mocked integrations. Require an explicit human approval step before any simulated consequential action; real deployment would require clinical, privacy, security, and regulatory review.

## First checkpoint

Read `docs/selected-projects.md`, then review [data sources](docs/data-sources.md) and the [synthetic dataset plan](docs/synthetic-dataset-plan.md). Follow the four milestone guides in order: [case engine](docs/milestone-1-case-engine.md), [document reading](docs/milestone-2-document-reading.md), [agentic intake](docs/milestone-3-agentic-intake.md), and [investigation/evals](docs/milestone-4-investigation-evals.md). Python and JSON storage are selected. M2 uses the model connector directly for structured extraction; LangGraph orchestrates M3–M4.
