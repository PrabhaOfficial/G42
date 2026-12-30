# Local app UI flow guide (M1 + M2)

This guide walks through the browser UI step by step. It explains who does what, which values to
enter, what to change, and what to check after each step. All data is fictional. Nothing
contacts a real insurer, TPA or hospital system.

## 1. Start clean

```powershell
.\.venv\Scripts\Activate.ps1
python -m claims init --reset --yes     # reload the 3 mock cases into data\working
python -m claims.ui                     # API at :8000 (/docs), UI at http://127.0.0.1:8501
```

The UI sends every action to the local FastAPI service. You can try the same calls in Swagger at
http://127.0.0.1:8000/docs.

You can also reset from the UI: open the sidebar **Working data** expander, tick **Discard working
changes and reload mock data**, then click **Reset working data**. Only staff actors (`desk` or
`supervisor`) can do this.

`data\mock\seed.json` is the source of truth and is never modified. Every action changes only
`data\working\database.json`. Reset whenever you want to repeat a flow from the start.

## 2. Players

| Player | UI actor | Role | Can do |
|---|---|---|---|
| Patients | none: Surya `PAT-SURYA`, Karthi `PAT-KARTHI`, Kamal `PAT-KAMAL`, Rajini `PAT-RAJINI` (spare, for new cases) | Data subject | Nothing in the UI; appears only as data on the case |
| Hospital insurance desk | `desk` | DESK_STAFF | Edit facts, add and review expenses, upload/review documents, draft, approve, send, close |
| Desk supervisor | `supervisor` | SUPERVISOR | Same as desk. Use it to practise a second reviewer. |
| Insurer / TPA (simulated) | `payer` | MOCK_PAYER | Manually record the fictional payer's response |
| Scheduler | `system` | SYSTEM | Only **Evaluate deadlines** |
| Policy rules | `RULE-DEMO-A-v1` | Reference data | Defines the windows and timers shown under **Teaching rules** |
| Hospitals | Agar `HSP-AGAR` (network), FullLife `HSP-FULLLIFE` (network), SunLife `HSP-SUNLIFE` (non-network) | Reference data | Network status decides whether cashless is possible |

Choose the actor from the sidebar **Demo actor** list. This simulates roles for learning; it is not
real authentication.

Actions outside the selected actor's permissions are **hidden**, not greyed out. The payer sees
the response-entry form only when a request awaits a reply, but no staff actions, reset controls or deadline evaluation. The system
actor sees deadline evaluation but no request actions. Everyone can still read case data and
verify replay. Permitted actions may remain disabled until their workflow prerequisites are met
(for example, staff cannot send an unapproved draft, and reset still requires confirmation).

## 3. Screen layout

- **Sidebar:** demo actor, case search, case selector, Refresh, Working data (reset), and the clock.
- **Metrics:** Cases, Needs attention, Waiting on payer, Closed.
- **Overview tab:** case facts, claims, open issues, deadlines, **Evaluate deadlines**, **Edit case
  facts / record discharge**, **Resolve an issue**, **Close or convert a claim**, **Teaching rules**.
- **Requests tab:** **Draft request**, **Review request** with the buttons Approve / Send to mock
  payer / Revoke / Reject draft, **Edit request**, **Payer responses** and **Record payer response**.
- **Expenses tab:** expense table, **Review expense**, **Add expense**.
- **Documents tab:** upload `.txt` / text-layer `.pdf`, inspect AI field proposals with source quotes,
  download the original, retry failed extraction, and review/correct fields as one batch.
- **History tab:** append-only events, approval history, **Verify replay**.
- **Bottom of the page:** **Create a new fictional case**.

Before extracting, configure `config\ai.toml` from `config\ai.example.toml` and run
`python -m claims ai-check`. The model is not called until a staff actor uploads a document.

### Upload and review a document

1. Select the relevant case and the `desk` or `supervisor` actor; open **Documents**.
2. Upload a fictional UTF-8 `.txt` or a text-layer `.pdf` (maximum 8 MiB / 30 pages).
   Scanned PDFs show `NO_TEXT_LAYER`; OCR is not part of this milestone.
   Starter `.txt` files are in `data\mock\documents`; the intentionally mismatched receipt is in
   `data\mock\variants\CASE-0002`.
3. Click **Extract document fields**. Python stores the original and extracts text; the configured
   model proposes a document type and typed fields with page/quote evidence.
4. Inspect the proposal and source pages. Unsupported quotes, missing fields, amount/date problems,
   and conflicts are flagged. If model setup/network fails, the original remains stored; configure
   the model and click **Retry extraction**, or enter values manually.
5. In **Fields to accept (JSON)**, keep correct values, edit corrections, and remove fields to reject
   them. Choose the confirmed document type and click **Save reviewed fields**. For scanned docs,
   enter values manually and include a review note if rejecting all fields.
6. Accepted values remain attached to the document with reviewer, timestamp, and source. They do
   not overwrite claim facts or automatically decide medical relatedness.

## 4. Time, money and the clock

- Storage uses UTC. The screen shows IST (UTC+05:30). Type times in IST as `YYYY-MM-DD HH:MM:SS`.
- Money is stored as integer paise and shown in INR with Indian grouping, e.g. `INR 1,00,000.00`.
  Type amounts in INR, e.g. `100000` or `500.50`. You can use at most two decimal places.
- **Clock** options in the sidebar:
  - **Demo / last event** (default): time is frozen at the case's latest event, so results repeat.
  - **Custom IST:** choose **Action date (IST)** and **Action time (IST)**. Use this to move time
    forward, for example before recording a discharge.
  - **Current time:** the real clock. Mock dates are in 2026, so deadlines may look odd.
- Time can only move forward within a case. An earlier time is rejected with
  `Clock cannot move backwards within a case.`

## 5. Core rules you will see

1. Each outbound request goes through **Draft → Approve → Send → user-entered payer reply**. You
   cannot send before approval; the app does not generate the reply.
2. An approval is tied to the request's content hash. If you edit a draft or an approved request,
   it goes back to Draft and needs a fresh approval.
3. In reimbursement, every expense must be **CONFIRM**ed or **EXCLUDE**d before a claim submission.
   The submitted amount equals the total of the confirmed expenses assigned to that claim.
4. Expense timing decides the claim:
   - Inpatient bills go to `MAIN`.
   - Pre- and post-hospitalisation bills go to the supplementary `PREPOST` claim.
   - Outside-window bills cannot be confirmed; you must exclude them.
5. `DISCHARGE_AUTH` and `CLAIM_SUBMISSION` require a discharge time.
6. Once a request is drafted, you can only add missing admission, discharge or intimation times.
   You cannot overwrite existing facts.
7. After sending, switch to `payer` (or remain as staff) and use **Record payer response** to
   transcribe the fictional reply, including a unique reference and any required amount/reason.
8. A rejected action shows a red error and adds a `COMMAND_REJECTED` warning under **Open issues**.
   This is how the audit trail records it. Resolve the warning with a reason once you have read it.

### Choosing a request type

In **Requests → Draft request**, select the **Claim** first. **Request type** now shows only
types applicable to that claim's current stage and recorded prerequisites. Changing either selector
updates the explanation immediately, before clicking **Create draft**, without saving a case event.
The remaining fields still need an explicit form submission.

| Request type | Meaning | Applicable claims / stage |
|---|---|---|
| `PREAUTH` | Initial cashless authorisation, not settlement | Cashless `MAIN` in Preauth draft (CASE-0001 initially) |
| `ENHANCEMENT` | Ask for a revised, higher authorised total | Cashless `MAIN` after pre-auth approval, only when more authorisation is needed |
| `DISCHARGE_AUTH` | Ask for final discharge authorisation | Cashless `MAIN` after pre-auth approval, or retry after discharge denial; discharge time required |
| `CLAIM_SUBMISSION` | Submit the final claim for settlement | Cashless `MAIN` after final authorisation; reimbursement `MAIN` or `PREPOST` while Collecting, after discharge and expense review |
| `QUERY_REPLY` | Answer the latest payer query on the same claim | Any claim currently awaiting a query response; supply the latest payer reference |

For the seeded cases: CASE-0001 follows `PREAUTH → DISCHARGE_AUTH → CLAIM_SUBMISSION`.
CASE-0002 uses `CLAIM_SUBMISSION` on `PREPOST`; CASE-0003 uses it on `MAIN` and then `PREPOST`.
Enhancement and query replies are conditional, not mandatory steps.

Yellow warnings explain missing prerequisites, such as a missing discharge time, unreviewed expenses,
an empty claim, or an already-active request. When no type is available, the selector is disabled
and no new draft can be submitted. Settled/closed claims do not offer new requests.
An enhancement also warns to enter the **revised total**, not just the extra amount.
The payer-reference input appears only for `QUERY_REPLY`.
When switching back from the payer role, reselect the intended claim if needed.

The UI and command engine share the same readiness rules. UI guidance is advisory; commands still
validate amounts, references, approvals and current state, including changes made in another session.

## 6. Case walkthroughs

Act as `desk` unless a step says otherwise. Keep **Mock channel** at its default. Leave **Amount**
blank so the engine uses the estimate or the expense total.

### CASE-0001: Planned cashless admission to settlement

**Story:** Surya has a planned admission at network hospital Agar Hospital (`HSP-AGAR`), with an estimate of
INR 1,00,000. The hospital asks the insurer for pre-authorisation, then discharge authorisation,
then final settlement.

| # | Actor | Where | Enter / click | Expected result |
|---|---|---|---|---|
| 1 | desk | Sidebar | Case `CASE-0001`, Clock `Demo / last event` (10 Mar 2026 08:30 IST) | Path Cashless; claim `MAIN` Preauth draft; Intimation deadline Met |
| 2 | desk | Requests → Draft request | Claim `MAIN`, Request type `PREAUTH`, Note `Planned admission`, **Create draft** | `REQ-0001` Draft, amount INR 1,00,000.00 |
| 3 | desk | Requests → Review request | Select `REQ-0001`, read the content hash, **Approve** | Status Approved; a row appears in History → Approval history |
| 4 | desk | Same | **Send to mock payer** | Status Sent; claim waits on the payer; Cashless response deadline (60 min) Open |
| 5 | payer | Requests → Record payer response | Request `REQ-0001`, Reference `SURYA-REF-1`, Type `APPROVED`, Amount `100000`, **Record response** | Claim Preauth approved; response listed under Payer responses |
| 6 | desk | Sidebar | Clock `Custom IST`, date `2026-03-12`, time `10:30` | Action time 12 Mar 2026 10:30 IST |
| 7 | desk | Overview → Edit case facts / record discharge | **Discharged at (IST)** `2026-03-12 10:00:00`, **Save facts** | Discharge shown; discharge deadline appears |
| 8 | desk → payer | Requests | Draft `MAIN` / `DISCHARGE_AUTH`, Approve, Send (`REQ-0002`); enter unique reference `SURYA-REF-2`, Type `APPROVED`, Amount `100000` | Claim Final approved |
| 9 | desk → payer | Requests | Draft `MAIN` / `CLAIM_SUBMISSION`, Approve, Send (`REQ-0003`); enter unique reference `SURYA-REF-3`, Type `SETTLED`, Amount `100000` | Claim Settled; Settled amount INR 1,00,000.00 |
| 10 | desk | Overview → Close or convert a claim | Target `MAIN`, action Close, reason `Staff reviewed mock settlement`, **Apply claim action** | Claim and case Closed; Closed metric +1 |
| 11 | any | History → Verify replay | Click it | Replay matches stored state |

### CASE-0002: Simple reimbursement, post-discharge pharmacy bill

**Story:** Karthi was treated at non-network hospital SunLife Hospital (`HSP-SUNLIFE`), paid directly, and
later bought medicine for INR 500 on 19 Mar. That bill falls inside the 60-day
post-hospitalisation window.

| # | Actor | Where | Enter / click | Expected result |
|---|---|---|---|---|
| 1 | desk | Sidebar | Case `CASE-0002`, Clock `Demo / last event` (20 Mar 2026 08:30 IST) | Path Reimbursement; claims `MAIN` and `PREPOST` Collecting |
| 2 | desk | Expenses | Check `EXP-1` | Timing Post-hosp, INR 500.00, not yet reviewed |
| 3 | desk | Expenses → Review expense | Expense `EXP-1`, decision `CONFIRM`, reason `Pharmacy bill linked to discharge advice`, **Save review** | Assigned to `PREPOST` |
| 4 | desk | Requests → Draft request | Claim `PREPOST`, type `CLAIM_SUBMISSION`, **Create draft** | `REQ-0001` Draft, INR 500.00 |
| 5 | desk → payer | Requests | Approve, Send; enter unique reference `KARTHI-REF-1`, Type `SETTLED`, Amount `500` | `PREPOST` Settled, INR 500.00 |
| 6 | desk | Overview → Close or convert a claim | Target `PREPOST`, Close, reason `Supplementary settled` | `PREPOST` Closed |

The case stays **Open** because `MAIN` is still collecting the hospital bill. This is expected.
You can finish it with optional steps 7 to 10:

| # | Actor | Where | Enter / click | Expected result |
|---|---|---|---|---|
| 7 | desk | Expenses → Add expense | ID `EXP-2`, Service date `2026-03-11`, Description `DEMO hospital bill`, Amount `15000` | Timing Inpatient |
| 8 | desk | Review expense | `EXP-2`, `CONFIRM`, reason `Final hospital bill verified` | Assigned to `MAIN` |
| 9 | desk | Requests | Draft `MAIN` / `CLAIM_SUBMISSION`, Approve, Send (`REQ-0002`) | Sent, INR 15,000.00 |
| 10 | payer | Requests → Record payer response | Request `REQ-0002`, Reference `KARTHI-REF-2`, Type `SETTLED`, Amount `15000`, **Record response** | `MAIN` Settled; close it to close the case |

Enter a new reference and the amount stated in the fictional payer reply for each request. The
engine validates that the recorded settlement amount matches the claim request.

### CASE-0003: Reimbursement with a direct-paid pre-hospital MRI

**Story:** Kamal paid for an MRI on 1 Mar (INR 6,500), was admitted on 10 Mar and discharged
on 12 Mar at SunLife Hospital. The hospital bill is INR 1,00,000. Staff confirm that the MRI is related to the
admission. Date rules alone cannot prove that.

| # | Actor | Where | Enter / click | Expected result |
|---|---|---|---|---|
| 1 | desk | Sidebar | Case `CASE-0003`, Clock `Demo / last event` (13 Mar 2026 08:30 IST) | `EXP-1` Pre-hosp INR 6,500; `EXP-2` Inpatient INR 1,00,000 |
| 2 | desk | Expenses → Review expense | `EXP-1`, `CONFIRM`, `Demo staff confirmed relation to admission` | Assigned to `PREPOST` |
| 3 | desk | Same | `EXP-2`, `CONFIRM`, `Demo staff verified hospital bill` | Assigned to `MAIN` |
| 4 | desk → payer | Requests | Draft `MAIN` / `CLAIM_SUBMISSION` (`REQ-0001`), Approve, Send; enter unique reference `KAMAL-MAIN-1`, Type `SETTLED`, Amount `100000` | `MAIN` Settled INR 1,00,000 |
| 5 | desk → payer | Requests | Draft `PREPOST` / `CLAIM_SUBMISSION` (`REQ-0002`), Approve, Send; enter unique reference `KAMAL-PREPOST-1`, Type `SETTLED`, Amount `6500` | `PREPOST` Settled INR 6,500 |
| 6 | desk | Overview | Close `MAIN` and `PREPOST` with reasons | Case Closed; settled total INR 1,06,500 |

Submit `MAIN` before `PREPOST`; record each payer reply against the matching request.

## 7. What you can modify

| Item | Where | Allowed |
|---|---|---|
| Case facts | Overview → Edit case facts | Before the first draft: any field except case ID and patient ID. After drafting: only missing admission, discharge or intimation times. |
| Request note or amount | Requests → Edit request | Only Draft or Approved (unsent) requests. Saving puts the request back to Draft and needs a new approval. |
| Expense | Expenses → Add or Review | Until that expense's claim is sent. Review requires a reason. |
| Issue | Overview → Resolve an issue | Warnings need a reason. Blocking facts need a correction. Timeouts need a payer response. |
| Claim | Overview → Close or convert | Close only settled, rejected or finished claims. Convert only a denied cashless pre-auth. |
| Events and approvals | History | Read-only. The event history is append-only. |

## 8. Guardrails to explore manually

Run these on a fresh reset with `CASE-0001`. Each should show a red error and change nothing
except the audit trail.

| Try | Expected message |
|---|---|
| Draft `PREAUTH`, then try **Send to mock payer** before approving | Send button disabled (CLI: `Send requires an approved, unsent request.`) |
| Switch to `payer` | Approve, Send, Revoke, Reject draft, reset and deadline evaluation are hidden |
| Switch to `system` | Request actions and reset are hidden; Evaluate deadlines remains available |
| Approve, then edit the note with **Save revised draft** | Status returns to Draft; you must approve again |
| Look for `DISCHARGE_AUTH` before pre-auth approval | It is not offered. After approval it remains hidden until discharge is recorded, with a warning explaining why. |
| Amount `1.001` | `Use at most two decimal places for INR.` |
| Custom IST clock earlier than the last event | `Clock cannot move backwards within a case.` |
| Discharge time `12-03-2026 10:00` | `Use YYYY-MM-DD HH:MM:SS for IST timestamps, or leave an unknown time blank.` |
| CASE-0002: add expense `EXP-3`, date `2026-01-01`, then CONFIRM it | `Cannot confirm an outside-window or undetermined expense.` Exclude it instead. |
| CASE-0002: try to draft while an expense is unreviewed | No request type is available; the warning says `Review or exclude all expenses before reimbursement submission.` |
| Record the same manual payer reference twice | Second response is reported as `DUPLICATE` and ignored |

## 9. Create your own case

Use **Create a new fictional case** at the bottom of the page.

1. Enter the case and patient details:
   - Case ID: `CASE-0101`. Fictional patient: `Rajini (PAT-RAJINI)`. Policy: `POL-DEMO-A`.
   - Hospital: `Agar Hospital` or `FullLife Hospital` for cashless, `SunLife Hospital` for reimbursement.
   - Mode, admission type and estimate (e.g. `50000`).
2. Enter times in IST:
   - Planned admission at: e.g. `2026-04-03 09:00:00`.
   - Intimated at: e.g. `2026-04-01 09:00:00`.
   - Admitted at: e.g. `2026-04-03 09:00:00`.
   - Leave **Discharged at** blank until discharge.
3. Click **Create case**. Manually record each fictional payer reply using **Record payer
   response**, with a unique reference. For example, use `APPROVED` with an amount for pre-auth,
   and `SETTLED` for a claim submission.
4. Cashless at a non-network hospital, or a late intimation, appears under **Open issues** or
   **Needs attention**. Fix the facts or resolve the issue with a reason.

## 10. Troubleshooting

| Symptom | Fix |
|---|---|
| An action is missing | Check the actor role; actions outside its permissions are hidden. |
| An available action is greyed out | Check the request status or required confirmation. |
| Old cases still visible after reset | Click **Refresh**, or restart `python -m claims.ui`. |
| `Clock cannot move backwards` | Use **Demo / last event**, or choose a later Custom IST time. |
| `OUTCOME_UNKNOWN` on legacy working data | Enter the payer's response manually to reconcile; never resend. |
| Database locked / busy | Another CLI command or UI action is writing. Wait and retry. |
| Want a clean slate | `python -m claims init --reset --yes` |

## 11. Playwright walkthrough (deferred)

Automated workflow/test execution is paused until the application is complete, as requested. The
Playwright walkthrough remains in `tests\walkthrough.py` for later visual validation; it uses an
isolated practice store, and its payer steps now require a user-entered fictional response. Do not
run it during the current build.
