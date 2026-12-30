# Milestone 1: Data Model and Implementation Mapping

This is the conceptual data model for the [Milestone 1 claim case engine](milestone-1-case-engine.md).
Milestone 1 now uses Python and a single mutable JSON database, initialized from static JSON fixtures.
The field tables below remain the broader design; the implementation mapping explains the smaller first release.

## Implemented JSON mapping

- `data\mock\seed.json` contains reference data and three demo scenarios. `data\working\database.json`
  contains a copy plus each case's current state and append-only event snapshots.
- Fictional patients (Surya, Karthi, Kamal, Rajini) and hospitals (Agar, SunLife, FullLife) are
  reference entries with readable IDs such as `PAT-SURYA` and `HSP-AGAR` plus a display `name`.
- Patient membership and hospital network entries are embedded in the mock policy. Insurer/TPA
  directories, identity documents and multi-policy balance tracking are not needed for this release.
- Claim IDs (`MAIN`, `PREPOST`, and `REIMBURSEMENT` after conversion) are local to a case.
  Expenses must be staff-reviewed before being assigned to a reimbursement claim.
- Requests have `DRAFT`, `APPROVED`, `SENT`, `RESPONDED`, `OUTCOME_UNKNOWN`, or `CANCELLED`
  status. Draft means awaiting staff review; approval decisions are recorded separately.
- Claims retain their workflow state when blocked; open blocking issues prevent outbound actions.
  Cashless claims explicitly submit claim documents after `FINAL_APPROVED`, then await settlement.
- `reference_hash` detects accidental edits to reference records. Each case's event hashes and
  snapshots detect projection/history mismatch and support deterministic replay, not production-grade authentication.
- Initial facts can be corrected before drafting. Later commands may append expenses/documents
  and record missing admission/discharge/intimation dates. Submitted bills and established dates
  are not silently rewritten; broader correction workflows are deferred.
- Clock rules use the documented IST boundaries and UTC persistence. Supplementary submission
  starts from the end of the post-hospitalisation window. Rules and values in fixtures are teaching examples.
- There is no supervisor amount threshold in this release: both demo staff roles can approve.

Where each part of the model lives in code (`src\claims\`):

| Model concern | Module |
|---|---|
| Status, role, request, response, issue and deadline vocabularies | `domain/constants.py` (StrEnums) |
| Case state, rule set, facts and database shapes | `domain/types.py` |
| Field validation (IDs, paise, facts, reference data) | `domain/validation.py` |
| Claim path and expense timing / window rules | `domain/routing.py`, `domain/assessment.py` |
| Deadlines (UTC storage, IST day boundaries) | `domain/deadlines.py`, `domain/clock.py` |
| Events, hashes and replay | `application/audit.py`, `domain/hashing.py` |
| Mock → working copy | `application/seeding.py`, `infrastructure/json_store.py` |
| IST presentation | `cli/presenter.py` |

All data is fictional. No real Aadhaar, ABHA, PAN, policy numbers, names or medical documents.

---

## 1. Key modelling decisions

| # | Decision | Why |
|---|---|---|
| D1 | A **Case** is **one hospitalisation episode** (one patient, one policy, one admission). | It matches how hospital insurance desks and TPAs track work. |
| D2 | A case holds one or more **Claims**. The main claim is **cashless** or **reimbursement**. Pre- and post-hospitalisation bills form a **separate supplementary claim** linked to the same case. | In India, pre/post bills are often filed after the main claim, even when the main claim was cashless. Making pre/post a separate path would hide this. |
| D3 | **Each claim has its own state machine.** The case status is a summary derived from its claims and open issues. | Cashless and reimbursement states must never mix. |
| D4 | Every message to or from the insurer/TPA is stored as a **PayerRequest** or **PayerResponse**: pre-auth, enhancement, discharge authorization, claim submission, query reply. | One pattern covers all communication and makes channel adapters simple later. |
| D5 | Insurer rules (windows, deadlines, clocks) live in a **versioned PolicyRuleSet**, not in code. | Policies differ; rules must be traceable to their source and version. |
| D6 | The **Event** log is append-only. Current state can be rebuilt from it. | Auditability and replay testing. |
| D7 | An **Approval** is bound to an exact request version and content hash. | Editing a draft must invalidate the earlier approval. |
| D8 | Anything unclear creates an **Issue** (the "Needs human attention" queue) instead of a guess. | Safe handling of missing or conflicting facts. |
| D9 | Money is stored as **integer paise**. All timestamps are **stored and processed in UTC** and **converted to IST (Asia/Kolkata) only for display**. | No floating-point errors; one unambiguous time base for clocks, ordering and replay. |
| D10 | Calendar-date rules (pre/post windows, submission days) use the **IST calendar date** derived from the UTC timestamp. | Policies count days in Indian dates. An admission at 01:00 IST on 10 March is 19:30 UTC on 9 March, so using the UTC date would be off by one day. |

---

## 2. Entity overview

```mermaid
erDiagram
    INSURER ||--o{ POLICY : issues
    TPA ||--o{ POLICY : administers
    POLICY ||--|| POLICY_RULE_SET : "uses version"
    POLICY ||--o{ POLICY_MEMBER : covers
    PATIENT ||--o{ POLICY_MEMBER : "is insured as"
    HOSPITAL ||--o{ NETWORK_AGREEMENT : has
    INSURER ||--o{ NETWORK_AGREEMENT : with

    CASE }o--|| PATIENT : for
    CASE }o--|| POLICY : under
    CASE }o--|| HOSPITAL : at
    CASE ||--|| ENCOUNTER : describes
    CASE ||--o{ CLAIM : contains
    CASE ||--o{ EXPENSE : has
    CASE ||--o{ DOCUMENT : has
    CASE ||--o{ DEADLINE : tracks
    CASE ||--o{ ISSUE : raises
    CASE ||--o{ EVENT : logs

    CLAIM ||--o{ PAYER_REQUEST : sends
    PAYER_REQUEST ||--o{ PAYER_RESPONSE : receives
    PAYER_REQUEST ||--o{ APPROVAL : "requires"
    CLAIM ||--o{ EXPENSE : includes
    EXPENSE }o--o{ DOCUMENT : "evidenced by"
    USER ||--o{ APPROVAL : decides
```

**Reference data** (set up once): Insurer, TPA, Hospital, NetworkAgreement, Policy, PolicyMember, PolicyRuleSet, Patient, User.
**Case data** (per episode): Case, Encounter, Claim, Expense, Document, PayerRequest, PayerResponse, Approval, Deadline, Issue, Event.

---

## 3. Conventions

| Item | Convention |
|---|---|
| IDs | Prefixed strings: `CASE-0001`, `CLM-0001`, `EXP-0001`, `REQ-0001`, `RSP-0001`, `EVT-000001`. Never reuse an ID. |
| Money | `*_paise` integer fields (₹1,250.00 → `125000`). Currency is always INR in Milestone 1. |
| Timestamps | Stored in **UTC**, ISO 8601 with `Z`, e.g. `2026-03-10T03:45:00Z`. Field names end in `_at`. Never store local-offset timestamps. |
| Display | Converted to **IST (Asia/Kolkata, UTC+05:30)** only in the UI, CLI output, reports and draft letters, e.g. `10 Mar 2026, 09:15 IST`. |
| Input | Staff enter times in IST. They are converted to UTC at the boundary (API, CLI or seed loader) before validation and storage. |
| Dates | `YYYY-MM-DD` fields (e.g. `service_date`, `advised_on`) are **IST calendar dates** with no time. A date derived from a timestamp (e.g. admission date) = convert UTC → IST, then take the date. |
| Clocks | Minute-based clocks (1-hour cashless, 3-hour discharge) are computed in UTC. Day-based deadlines are computed on IST dates and stored as a UTC `due_at` at **23:59:59 IST** on the due date. |
| "Now" | The engine receives the current time as an injected UTC clock, so tests can fix it. |
| Enums | `UPPER_SNAKE_CASE`, with a fixed list and no free text. |
| Versioning | Mutable records have `version` (integer) for optimistic locking. |
| Soft data | Free-text notes are allowed, but rules never read them. |

---

## 4. Reference entities

### Patient (fictional)

| Field | Type | Req | Notes |
|---|---|---|---|
| patient_id | string | ✔ | `PAT-0001` |
| display_name | string | ✔ | Fictional name |
| date_of_birth | date | | Optional |
| gender | enum | | `FEMALE`, `MALE`, `OTHER`, `UNKNOWN` |
| mobile_masked | string | | e.g. `98XXXXXX10`; fictional |

### Insurer / TPA / Hospital

| Entity | Fields |
|---|---|
| Insurer | `insurer_id`, `name`, `grievance_contact` (fictional) |
| TPA | `tpa_id`, `name` |
| Hospital | `hospital_id`, `name`, `city`, `state`, `rohini_id_fake` (optional fictional registry ID) |
| NetworkAgreement | `hospital_id`, `insurer_id`, `tpa_id?`, `valid_from`, `valid_to`, `cashless_enabled` (bool) |

### Policy

| Field | Type | Req | Notes |
|---|---|---|---|
| policy_id | string | ✔ | `POL-DEMO-0001` |
| insurer_id | ref | ✔ | |
| tpa_id | ref | | Null if the insurer handles claims in-house |
| product_name | string | ✔ | Fictional product |
| policy_type | enum | ✔ | `INDIVIDUAL`, `FAMILY_FLOATER`, `GROUP` |
| start_date / end_date | date | ✔ | Coverage period |
| sum_insured_paise | int | ✔ | |
| rule_set_id | ref | ✔ | Points to an exact PolicyRuleSet version |

### PolicyMember

| Field | Type | Req | Notes |
|---|---|---|---|
| policy_id | ref | ✔ | |
| patient_id | ref | ✔ | |
| member_id | string | ✔ | Fictional e-card number |
| relationship | enum | ✔ | `SELF`, `SPOUSE`, `CHILD`, `PARENT`, `OTHER` |
| cover_start_date | date | ✔ | Used for waiting periods in later milestones |

### PolicyRuleSet (versioned configuration)

| Field | Type | Example | Used for |
|---|---|---|---|
| rule_set_id | string | `RS-DEMO-A-v1` | |
| effective_from / to | date | | Choosing the right version |
| pre_hosp_days | int | 30 | Pre-hospitalisation window |
| post_hosp_days | int | 60 | Post-hospitalisation window |
| reimbursement_submit_days | int | 30 | Main reimbursement claim deadline, counted from discharge |
| post_hosp_submit_days | int | 15 | Supplementary claim deadline, counted from end of post window or last bill (see Q4) |
| intimation_planned_hours | int | 48 | Notice before a planned admission |
| intimation_emergency_hours | int | 24 | Notice after an emergency admission |
| cashless_decision_minutes | int | 60 | Insurer decision clock (IRDAI Master Circular 2024) |
| discharge_auth_minutes | int | 180 | Final discharge authorization clock |
| window_counting | enum | `CALENDAR_DAYS_EXCLUSIVE` | How to count days (see Q3) |
| source_refs | list | `["Mock policy A §4.2", "IRDAI MC 2024 cl.15"]` | Traceability |

Room rent, co-payment, waiting periods and exclusions are **added in Milestone 3**, when policy RAG is introduced.

### User

| Field | Type | Notes |
|---|---|---|
| user_id | string | `USR-01` |
| name | string | Fictional |
| role | enum | `DESK_STAFF`, `SUPERVISOR`, `SYSTEM`, `MOCK_PAYER` |

Only `DESK_STAFF` and `SUPERVISOR` can approve. `SYSTEM` and `MOCK_PAYER` never can.

---

## 5. Case entities

### Case

| Field | Type | Req | Notes |
|---|---|---|---|
| case_id | string | ✔ | `CASE-0001` |
| patient_id / policy_id / member_id | ref | ✔ | Must match an active PolicyMember |
| hospital_id | ref | ✔ | |
| network_status | enum | ✔ | Derived: `NETWORK`, `NON_NETWORK`, `UNKNOWN` (from NetworkAgreement on admission date) |
| main_claim_mode | enum | ✔ | `CASHLESS`, `REIMBURSEMENT`, `UNDETERMINED` |
| summary_status | enum | ✔ | Derived: `OPEN`, `NEEDS_ATTENTION`, `WAITING_ON_PAYER`, `CLOSED` |
| owner_user_id | ref | | Assigned staff |
| created_at | timestamp | ✔ | |
| version | int | ✔ | |

### Encounter (hospitalisation)

| Field | Type | Req | Notes |
|---|---|---|---|
| encounter_id | string | ✔ | `ENC-0001` (case number reused) |
| case_id | ref | ✔ | One per case |
| admission_type | enum | ✔ | `PLANNED`, `EMERGENCY`, `DAY_CARE` |
| advised_on | date | | Date the doctor advised admission |
| admitted_at | timestamp | | Null until admitted |
| discharged_at | timestamp | | Null until discharged |
| diagnosis_text | string | | Fictional |
| diagnosis_code | string | | Fictional ICD-style code, e.g. `DEMO-K35` |
| treating_doctor | string | | Fictional |
| estimated_cost_paise | int | | From the hospital estimate |

### Claim

| Field | Type | Req | Notes |
|---|---|---|---|
| claim_id | string | ✔ | `CLM-0001` |
| case_id | ref | ✔ | |
| claim_kind | enum | ✔ | `MAIN_CASHLESS`, `MAIN_REIMBURSEMENT`, `SUPPLEMENTARY_PRE_POST` |
| status | enum | ✔ | See Section 6 |
| amount_claimed_paise | int | | Sum of included expenses |
| amount_approved_paise | int | | From the latest payer approval |
| amount_settled_paise | int | | Final settled amount |
| payer_claim_ref | string | | Reference given by the mock TPA |
| converted_from_claim_id | ref | | Set when a denied cashless claim becomes reimbursement |
| version | int | ✔ | |

### Expense

| Field | Type | Req | Notes |
|---|---|---|---|
| expense_id | string | ✔ | |
| case_id | ref | ✔ | |
| claim_id | ref | | Which claim includes it (null = not yet assigned) |
| encounter_id | ref | | Hospital stay the bill belongs to. Set as proposed when added; kept on staff confirm, cleared on exclude |
| service_date | date | ✔ | |
| provider_name | string | ✔ | Lab, pharmacy or hospital |
| expense_type | enum | ✔ | `DIAGNOSTIC_TEST`, `CONSULTATION`, `PHARMACY`, `ROOM`, `PROCEDURE`, `OTHER` |
| description | string | ✔ | |
| amount_paise | int | ✔ | > 0 |
| paid_by | enum | ✔ | `PATIENT`, `CASHLESS_PAYER`, `UNKNOWN` |
| timing | enum | ✔ | Derived: `PRE_HOSP`, `INPATIENT`, `POST_HOSP`, `OUTSIDE_WINDOW`, `UNDETERMINED` |
| window_check | object | | `{ rule_set_id, window_start, window_end, result }`, stored for audit |
| relation_status | enum | ✔ | `PROPOSED`, `STAFF_CONFIRMED`, `STAFF_REJECTED`. Only staff confirm that a bill is for the same illness. |
| document_ids | list | | Supporting documents |

### Document (metadata only in Milestone 1)

| Field | Type | Notes |
|---|---|---|
| document_id | string | `DOC-0001` |
| case_id | ref | |
| doc_type | enum | `BILL`, `RECEIPT`, `LAB_REPORT`, `PRESCRIPTION`, `DISCHARGE_SUMMARY`, `ESTIMATE`, `ID_CARD`, `PAYER_LETTER`, `OTHER` |
| received_at | timestamp | |
| checksum_sha256 | string | Duplicate detection |
| storage_ref | string | Path to the fictional file |
| is_original | bool | Whether the original is required or held |

### PayerRequest (outbound)

| Field | Type | Req | Notes |
|---|---|---|---|
| request_id | string | ✔ | |
| claim_id | ref | ✔ | |
| request_type | enum | ✔ | `PREAUTH`, `ENHANCEMENT`, `DISCHARGE_AUTH`, `CLAIM_SUBMISSION`, `QUERY_REPLY` |
| in_reply_to_response_id | ref | | For query replies |
| channel | enum | ✔ | `MOCK_PORTAL`, `MOCK_EMAIL`, `MOCK_NHCX` |
| amount_requested_paise | int | | |
| content_version | int | ✔ | Increases on every edit |
| content_hash | string | ✔ | Hash of the payload, used by Approval |
| status | enum | ✔ | `DRAFT`, `AWAITING_APPROVAL`, `APPROVED`, `SENT`, `ACKNOWLEDGED`, `FAILED`, `OUTCOME_UNKNOWN`, `CANCELLED` |
| idempotency_key | string | ✔ | Prevents duplicate sends |
| sent_at | timestamp | | |

### PayerResponse (inbound)

| Field | Type | Req | Notes |
|---|---|---|---|
| response_id | string | ✔ | |
| request_id | ref | ✔ | |
| response_type | enum | ✔ | `APPROVED`, `PARTIALLY_APPROVED`, `QUERY`, `DENIED`, `SETTLED`, `PARTIALLY_SETTLED`, `REJECTED` |
| amount_paise | int | | Approved or settled amount |
| reasons | list | | `[{ code, text }]`, e.g. `MISSING_DOCUMENT` |
| external_ref | string | ✔ | Mock payer's own message ID; used for de-duplication |
| received_at | timestamp | ✔ | |

### Approval

| Field | Type | Req | Notes |
|---|---|---|---|
| approval_id | string | ✔ | |
| request_id | ref | ✔ | |
| content_version | int | ✔ | Must equal the request's current version |
| content_hash | string | ✔ | Must equal the request's current hash |
| reviewer_user_id | ref | ✔ | `DESK_STAFF` or `SUPERVISOR` only |
| decision | enum | ✔ | `APPROVED`, `REJECTED`, `REVOKED` |
| comment | string | | |
| decided_at | timestamp | ✔ | |

### Deadline

| Field | Type | Req | Notes |
|---|---|---|---|
| deadline_id | string | ✔ | |
| case_id / claim_id | ref | ✔ | |
| deadline_type | enum | ✔ | `INTIMATION`, `CASHLESS_DECISION`, `DISCHARGE_AUTH`, `REIMBURSEMENT_SUBMISSION`, `PRE_POST_SUBMISSION`, `QUERY_RESPONSE` |
| owner | enum | ✔ | `HOSPITAL`, `PATIENT`, `PAYER`, i.e. who must act |
| start_event_id | ref | ✔ | The event that started the clock |
| starts_at / warn_at / due_at | timestamp | ✔ | |
| rule_ref | string | ✔ | e.g. `RS-DEMO-A-v1.cashless_decision_minutes` |
| status | enum | ✔ | `OPEN`, `MET`, `BREACHED`, `CANCELLED` |

Payer-owned clocks (the 1-hour and 3-hour clocks) are **tracked and reported**. Breaching them creates an Issue for staff; the system does not act automatically.

### Issue ("Needs human attention")

| Field | Type | Notes |
|---|---|---|
| issue_id | string | |
| case_id / claim_id | ref | |
| code | enum | `PATH_UNCLEAR`, `MISSING_FACT`, `DATE_CONFLICT`, `OUTSIDE_WINDOW`, `NOT_IN_NETWORK`, `POLICY_INACTIVE`, `DEADLINE_NEAR`, `DEADLINE_BREACHED`, `DUPLICATE`, `PAYER_TIMEOUT`, `MALFORMED_RESPONSE`, `INVALID_TRANSITION` |
| severity | enum | `INFO`, `WARNING`, `BLOCKING` |
| message | string | Plain language |
| raised_by_event_id | ref | |
| resolved_by_user_id / resolved_at / resolution_note | | |

A claim with an open `BLOCKING` issue cannot move forward.

### Event (append-only)

| Field | Type | Notes |
|---|---|---|
| event_id | string | Sequential per case |
| case_id | ref | |
| occurred_at | timestamp | |
| actor_user_id | ref | Staff, `SYSTEM` or `MOCK_PAYER` |
| event_type | enum | e.g. `CASE_CREATED`, `ENCOUNTER_UPDATED`, `EXPENSE_ADDED`, `EXPENSE_RELATION_CONFIRMED`, `CLAIM_OPENED`, `REQUEST_DRAFTED`, `REQUEST_APPROVED`, `REQUEST_SENT`, `RESPONSE_RECEIVED`, `CLAIM_STATUS_CHANGED`, `DEADLINE_CREATED`, `DEADLINE_BREACHED`, `ISSUE_RAISED`, `ISSUE_RESOLVED` |
| payload | object | The change (before/after for status changes) |
| idempotency_key | string | Same key means the event is not applied twice |
| caused_by_event_id | ref | Causal chain |

---

## 6. Claim status values

### MAIN_CASHLESS

```text
PREAUTH_DRAFT -> PREAUTH_PENDING_APPROVAL -> PREAUTH_SUBMITTED
PREAUTH_SUBMITTED -> PREAUTH_QUERY | PREAUTH_APPROVED | PREAUTH_DENIED
PREAUTH_QUERY -> PREAUTH_SUBMITTED                 (after an approved reply)
PREAUTH_APPROVED -> ENHANCEMENT_SUBMITTED -> PREAUTH_APPROVED | PREAUTH_QUERY
PREAUTH_APPROVED -> DISCHARGE_AUTH_SUBMITTED -> FINAL_APPROVED | DISCHARGE_QUERY
FINAL_APPROVED -> SETTLED | PARTIALLY_SETTLED | REJECTED
PREAUTH_DENIED -> CONVERTED_TO_REIMBURSEMENT | CLOSED   (staff decision)
SETTLED | PARTIALLY_SETTLED | REJECTED -> CLOSED
```

### MAIN_REIMBURSEMENT and SUPPLEMENTARY_PRE_POST

```text
COLLECTING -> READY_FOR_REVIEW -> SUBMISSION_PENDING_APPROVAL -> SUBMITTED
SUBMITTED -> QUERY | SETTLED | PARTIALLY_SETTLED | REJECTED
QUERY -> SUBMITTED                                  (after an approved reply)
SETTLED | PARTIALLY_SETTLED | REJECTED -> CLOSED
```

Any status can move to `ON_HOLD` when a blocking Issue is raised, and back when it is resolved. Every other transition is refused and logged as `INVALID_TRANSITION`.

---

## 7. Rules and invariants (checked in code)

1. The admission date must fall within the policy period and the member's cover; otherwise raise `POLICY_INACTIVE`.
2. `discharged_at` ≥ `admitted_at` ≥ `advised_on` (when present); otherwise raise `DATE_CONFLICT`.
3. `MAIN_CASHLESS` is allowed only when `network_status = NETWORK` and the agreement is `cashless_enabled`.
4. A case has **at most one active main claim**. A cashless claim converted to reimbursement keeps a link to the original.
5. `SUPPLEMENTARY_PRE_POST` includes only expenses where `timing` is `PRE_HOSP` or `POST_HOSP` **and** `relation_status = STAFF_CONFIRMED`.
6. **Timing** is derived from dates only, never from diagnosis text. With D = days counted per `window_counting`:
   - `PRE_HOSP`: admission date − `pre_hosp_days` ≤ service date < admission date
   - `INPATIENT`: admission date ≤ service date ≤ discharge date
   - `POST_HOSP`: discharge date < service date ≤ discharge date + `post_hosp_days`
   - Anything else is `OUTSIDE_WINDOW`. If dates are missing, `UNDETERMINED`.
7. A PayerRequest can move to `SENT` only with an `APPROVED` Approval whose version and hash match the current content.
8. Editing a request increases `content_version` and moves it back to `DRAFT`; earlier approvals become void.
9. A PayerResponse with an already seen `external_ref` is ignored, and a `DUPLICATE` event is logged.
10. If a future transport times out after sending, retain `OUTCOME_UNKNOWN` and raise `PAYER_TIMEOUT`. Never automatically resend; ask a user to reconcile the outcome with a manually entered payer response. The current local workflow does not generate payer timeouts.
11. Amounts are never negative. Approved ≤ claimed, and settled ≤ approved, unless staff override with a recorded reason.
12. Replaying all events for a case gives the same stored state.
13. Every stored timestamp is UTC (`Z`). Inputs with another offset are converted at the boundary; timestamps without an offset are rejected.
14. Window and day-deadline checks use IST calendar dates derived from UTC, never the UTC date.

---

## 8. Example: one case (abridged JSON)

Planned surgery, cashless main claim, plus a pre-admission MRI paid directly.

```json
{
  "case": {
    "case_id": "CASE-0001", "patient_id": "PAT-0001", "policy_id": "POL-DEMO-0001",
    "member_id": "ECARD-DEMO-77", "hospital_id": "HSP-01",
    "network_status": "NETWORK", "main_claim_mode": "CASHLESS",
    "summary_status": "WAITING_ON_PAYER", "version": 7
  },
  "encounter": {
    "admission_type": "PLANNED", "advised_on": "2026-03-02",
    "admitted_at": "2026-03-10T02:30:00Z", "discharged_at": null,
    "diagnosis_code": "DEMO-K80", "estimated_cost_paise": 18500000
  },
  "claims": [
    { "claim_id": "CLM-0001", "claim_kind": "MAIN_CASHLESS",
      "status": "PREAUTH_SUBMITTED", "amount_claimed_paise": 18500000 },
    { "claim_id": "CLM-0002", "claim_kind": "SUPPLEMENTARY_PRE_POST",
      "status": "COLLECTING" }
  ],
  "expenses": [
    { "expense_id": "EXP-0001", "claim_id": "CLM-0002", "service_date": "2026-02-27",
      "provider_name": "Demo Diagnostics", "expense_type": "DIAGNOSTIC_TEST",
      "description": "MRI abdomen", "amount_paise": 650000, "paid_by": "PATIENT",
      "timing": "PRE_HOSP", "encounter_id": "ENC-0001", "relation_status": "STAFF_CONFIRMED",
      "window_check": { "rule_set_id": "RS-DEMO-A-v1", "window_start": "2026-02-08",
                        "window_end": "2026-03-09", "result": "INSIDE" } }
  ],
  "payer_requests": [
    { "request_id": "REQ-0001", "claim_id": "CLM-0001", "request_type": "PREAUTH",
      "channel": "MOCK_PORTAL", "content_version": 2, "content_hash": "sha256:…",
      "status": "SENT", "idempotency_key": "CLM-0001-PREAUTH-v2" }
  ],
  "approvals": [
    { "approval_id": "APR-0001", "request_id": "REQ-0001", "content_version": 2,
      "content_hash": "sha256:…", "reviewer_user_id": "USR-01", "decision": "APPROVED" }
  ],
  "deadlines": [
    { "deadline_id": "DL-0001", "claim_id": "CLM-0001", "deadline_type": "CASHLESS_DECISION",
      "owner": "PAYER", "starts_at": "2026-03-10T02:50:00Z",
      "due_at": "2026-03-10T03:50:00Z", "rule_ref": "RS-DEMO-A-v1.cashless_decision_minutes",
      "status": "OPEN" }
  ],
  "issues": []
}
```

---

## 9. Selected storage for Milestone 1

- **JSON event history and current-state records** in `data\working\database.json`; no SQLite.
- Static reference data and scenario definitions come from `data\mock\seed.json`.
- Each scenario contains initial facts and a fixed clock. Payer replies are entered manually by a user during the workflow; they are not stored as scenario scripts.
- `python -m claims init` preserves existing data. `python -m claims init --reset --yes`
  rebuilds only the working database from fixtures. See the [storage guide](../data/README.md).

---

## 10. Open decisions for your review

| # | Question | Proposed answer |
|---|---|---|
| Q1 | Should pre/post bills be a **separate supplementary claim** (D2), or be folded into the main claim? | Separate claim, with an option to attach to a main reimbursement claim if it is not yet submitted |
| Q2 | Should one case equal **one hospitalisation**? What about readmission for the same illness? | One case per admission; readmission is a new case with a `related_case_id` link (add later) |
| Q3 | How should window days be counted: is the admission day day 0? Are ends inclusive? | Configurable per rule set; default "pre: up to N days before admission, admission day excluded; post: up to N days after discharge day" |
| Q4 | When does the pre/post submission deadline start: discharge, end of the post window, or the last bill? | Configurable; default "within N days after the post-hospitalisation window ends" |
| Q5 | Should family-floater sum insured or balance tracking be in Milestone 1? | No; add it in Milestone 3 with the policy rules |
| Q6 | Should room rent, co-payment, waiting periods and exclusions be in Milestone 1? | No; Milestone 3 (policy RAG) and Milestone 4 (deductions) |
| Q7 | Should the payer-owned 1-hour and 3-hour clocks trigger anything automatically? | No; track, warn and raise an Issue only |
| Q8 | Storage for Milestone 1? | Selected: Python with JSON files, static mock fixtures and an explicitly resettable working database |
| Q9 | Are two approval roles (desk staff and supervisor) enough, or should high amounts need a supervisor? | Add an optional rule: amount above a threshold requires `SUPERVISOR` |
