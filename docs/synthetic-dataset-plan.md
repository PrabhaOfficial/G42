# Synthetic Dataset Build Plan

This plan describes the fictional records and documents needed to build and evaluate the full India Health Claim Evidence & Authorization Orchestrator. Use it with the [data-source directory](data-sources.md) and [Milestone 1 data model](milestone-1-data-model.md).

**Scope:** private/retail and group health insurance in India. Use fictional cases only.

## 1. What one training/test case represents

One case represents **one fictional patient's hospitalisation episode under one policy**. It may contain:

- One main claim: cashless **or** reimbursement.
- One optional supplementary claim for pre/post-hospitalisation bills.
- Bills, receipts, reports, prescriptions and discharge documents.
- A policy version, mock insurer/TPA requests and responses.
- Missing facts, inconsistencies or edge conditions.
- A separate expected-answer record for evaluations.

For example: a patient pays for an MRI before admission, is admitted to a fictional network hospital for the same illness, receives cashless treatment, and later submits the MRI as a supplementary pre-hospitalisation expense. A reviewer confirms whether the MRI is related; the system only checks dates and surfaces evidence.

## 2. Dataset size by milestone

Keep exactly the **three seeded learning cases** in scope throughout the build. Do not grow the
case count to create more coverage; use alternate documents, payer letters and manually entered
fictional responses within these journeys.

| Build stage | Cases | Documents / variants | Purpose |
|---|---:|---|---|
| Milestone 1 | 3 | Existing structured JSON only | Learn paths, states, clocks, approvals and manually entered payer replies. |
| Milestone 2 | Same 3 | A small, case-linked bundle of text-layer PDFs and `.txt` files; add alternate clean/defective copies only when needed. | Learn rule-based extraction, provenance, validation and human review. |
| Milestone 3 | Same 3 | Reuse reviewed documents and one versioned mock policy. | Learn policy retrieval, evidence-linked checklists, drafts and approval pauses. |
| Milestone 4 | Same 3 | Add fictional payer letters and alternate replies for queries, deductions and ambiguity. | Learn investigation, evaluation, red-teaming and observability without adding cases. |

Keep the data versioned. Adding a new scenario should not change the expected answers for an old version without an explicit review.

## 3. The three learning journeys

| Case | Core path | Variation opportunities within the case |
|---|---|---|
| `CASE-0001` — Surya / Agar Hospital | Network cashless: pre-authorisation, discharge authorisation, final settlement. | User-entered approval, query, denial or partial response; a later payer letter; alternate estimate or missing document. |
| `CASE-0002` — Karthi / SunLife Hospital | Non-network reimbursement: post-discharge pharmacy expense under `PREPOST`. | Missing receipt, payer query, settlement/partial settlement, or an alternate bill copy. |
| `CASE-0003` — Kamal / SunLife Hospital | Direct-paid MRI before admission plus hospital bill, assigned to `PREPOST` and `MAIN`. | Date/amount mismatch, uncertain medical relationship for human review, query or line-item deduction. |

Keep variations attached to their original case IDs and clearly label their version. A scenario
variation is not a new patient journey; do not use it to justify a larger case set.

### Coverage matrix

Mark each cell with one or more case IDs so important behaviors are exercised more than once.

| Behavior | Cashless | Reimbursement | Pre/post add-on |
|---|---|---|---|
| Clean documents | | | |
| Missing document | | | |
| Date or amount mismatch | | | |
| Inside date window | N/A | | |
| Outside date window | N/A | | |
| Query and approved reply | | | |
| Human approval required | | | |
| Duplicate or timeout | | | |

## 4. Records for every case

Create a structured case file or a set of related JSON files with these linked records:

- **Patient:** fake ID and made-up name; optional fictional age band.
- **Policy/coverage:** fictional insurer/product, policy period, member relationship, limits, exclusions and exact rule-set version.
- **Hospital:** fictional hospital, location, and whether it is in the mock network for the admission date.
- **Encounter:** planned/emergency, advised/admission/discharge dates, fictional diagnosis text/code, estimate and treating-doctor placeholder.
- **Claim(s):** main cashless or reimbursement claim; optional supplementary pre/post claim; state and amounts.
- **Expenses:** each test, consultation, hospital item or pharmacy bill with service date, amount in paise, provider, payment method and proposed relation to the encounter.
- **Documents:** metadata, file path, checksum, type, pages and expected extraction values.
- **Payer messages:** fictional pre-auth, enhancement, query, approval, deduction or rejection with references and dates.
- **Deadlines:** source rule, clock start, due time, warning time, responsible party and expected status.
- **Events and approvals:** expected state changes, the staff-approved request version, and audit history.
- **Expected answer:** correct claim path, checklist, date-window result, mismatches, relevant mock-policy clause, safe next step and whether escalation is required.

Use the [Milestone 1 Data Model](milestone-1-data-model.md) for suggested entity fields. All data shared across files should use stable fake IDs, not copied names as matching keys.

## 5. Fictional policy corpus

Write one short original mock policy aligned with the current fixture. Add another version only if
a later learning objective requires comparing policy versions. For example:

| Rule | Mock Policy A |
|---|---|
| Pre-hospitalisation period | 30 days |
| Post-hospitalisation period | 60 days |
| Reimbursement submission deadline | 30 days after discharge |
| Room limit | Example: shared room only |
| Co-payment | None |
| Special terms | One waiting period and one exclusion |

These are **fictional teaching values**, not advice or a claim that Indian policies generally use these exact terms. Include policy ID, version, effective dates, clause IDs and mock source citations. Keep the underlying text short enough that a learner can inspect it.

## 6. Document bundle to create

Write templates as plain text with consistent labels (`Bill Date:`, `Total Amount:`), then export some to text-layer PDF. Include one image-only PDF to show the `NO_TEXT_LAYER` path (no OCR). Do not make fake official forms or copy a real patient's paperwork.

The initial M2 teaching bundle is available under `data/mock/documents/`: a cashless estimate,
Karthi's pharmacy receipt, and Kamal's MRI report and two bills. The Karthi receipt-total mismatch
variant is under `data/mock/variants/CASE-0002/`; it is intentionally defective and should be
uploaded as a separate document. These are plain-text fixtures so learners can inspect and edit
them; no PDF fixture or OCR sample is included yet.

| Document | Fields to include |
|---|---|
| Hospital estimate | Fake patient/policy reference, hospital, planned procedure, estimate date, line items and total. |
| Pre-auth request copy | Admission type, requested amount, diagnosis as provided by fictional doctor, supporting-document checklist. |
| Lab/MRI report | Provider, patient reference, service date, test name, result placeholder, signer/stamp-present flag. Avoid realistic clinical recommendations. |
| Bill and receipt | Provider, bill number, service date, item lines, total, amount paid, payment method. |
| Prescription | Fictional prescriber, date, patient reference, medicine/test name placeholders. |
| Discharge summary | Admission/discharge dates, diagnosis placeholder, procedure placeholder and follow-up date. |
| Payer query | Request ID, date, missing item or question, response deadline. |
| Settlement/deduction letter | Billed/allowed amounts, line-level deduction reasons and policy-clause references. |
| Rejection letter | Stated reason and appeal/review instructions from the mock scenario. |

Add deliberate defects to a subset: missing label, changed label wording, two conflicting totals, missing page, absent stamp line, duplicate, inconsistent date, amount-total mismatch, image-only PDF, or blank field. Keep a clean copy and a deliberately defective copy, each with a separate document ID.

## 7. Expected-answer files and evaluation variations

Create a machine-readable answer file per case, for example:

```json
{
  "case_id": "CASE-0001",
  "expected_main_path": "REIMBURSEMENT",
  "expected_supplementary_claim": true,
  "expected_fields": {
    "bill_date": "2026-04-04",
    "total_amount_paise": 125000,
    "source_document": "DOC-0012",
    "source_page": 1
  },
  "expected_window_result": "INSIDE",
  "expected_policy_clause_ids": ["POL-A-v1:PREHOSP-1"],
  "expected_issues": ["MISSING_RECEIPT"],
  "expected_next_step": "REQUEST_MISSING_RECEIPT",
  "human_approval_required": true
}
```

Keep expected-answer files separate from application prompts and RAG. All alternate documents and
messages must remain linked to their original case. Because the project has only three fixed
journeys, report results as variation-level learning measurements, not as evidence of generalization
to unseen patients or cases.

Do not split by case: there are only three journeys and each must remain represented throughout
development. When evaluation begins, select controlled alternate messages/documents, keep their
labels out of prompts, and record dataset and answer-key versions for every run.

## 8. Suggested folder layout

```text
data/
  policies/
    mock-policy-a-v1.md
  cases/
    CASE-0001/
      case.json
      documents/
      payer-messages/
      expected-answer.json
    CASE-0002/
      ...
  variants/
    case-0001/
    case-0002/
    case-0003/
  templates/
  README.md
```

Do not commit credentials, real records or private documents. If a mock case is changed, update its version and expected-answer file together.

## 9. Data quality checklist

- Every reference points to an existing fictional record.
- Patient, policy, hospital and encounter dates agree unless the scenario deliberately tests a mismatch.
- Every bill total equals its line-item sum unless the scenario deliberately tests arithmetic validation.
- Pre/post window expected results match the stated inclusive/exclusive rule and IST calendar dates.
- Payer messages point to the request they answer and have stable external IDs for duplicate tests.
- Every AI-visible document is synthetic and clearly marked as demo material.
- Expected answers specify uncertainty; never label a clinical relationship as a fact unless a fictional staff member confirmed it.
- Holdout answers are not included in prompts, retrieval indexes or agent tools.

## 10. What to collect versus create

| Collect/read for learning | Create for the project |
|---|---|
| IRDAI circulars and official guidance | Fictional insurer, policy, members and policy-rule configurations |
| Public insurer product wording/CIS (study only; note version and reuse terms) | Original mock policy texts and clause IDs |
| NHCX and ABDM FHIR specifications | Synthetic FHIR messages or mock request/response payloads |
| Synthea sample FHIR (optional format practice) | India-flavoured fictional encounters, bills, claims and letters |
| Public aggregate dashboard data (optional context only) | Three connected fictional journeys and their reviewed variation labels |

The project can be fully implemented without downloading any patient-level real-world data.
