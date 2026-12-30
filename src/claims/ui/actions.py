"""Streamlit action forms. All writes go through the API (ClaimEngine), including approvals."""

import hashlib
import json
from collections.abc import Callable
from typing import Any
from uuid import uuid4

import streamlit as st

from claims.domain.case_state import find_item
from claims.domain.constants import (
    AWAITING_PAYER,
    SEND_STATES,
    STAFF_ROLES,
    AdmissionType,
    Channel,
    ClaimMode,
    DocumentType,
    RequestStatus,
    RequestType,
    ResponseType,
    ReviewDecision,
)
from claims.domain.errors import DomainError, require
from claims.domain.hashing import digest
from claims.domain.request_rules import active_request, draft_blocker
from claims.domain.validation import TIMESTAMP_FACTS
from claims.ui.client import ApiClient
from claims.ui.presentation import (
    amount_input,
    label,
    money,
    named,
    paise_input,
    table,
    timestamp_input,
    timestamp_value,
)

REQUEST_GUIDANCE = {
    RequestType.PREAUTH: (
        "Initial cashless authorisation: ask the insurer/TPA to authorise the planned admission amount. "
        "Use MAIN on a cashless case, such as CASE-0001. This is not final settlement."
    ),
    RequestType.ENHANCEMENT: (
        "Revised cashless authorisation: request a higher authorised total after pre-auth approval. "
        "Use this only when additional authorisation is needed, not for routine discharge."
    ),
    RequestType.DISCHARGE_AUTH: (
        "Final cashless authorisation: ask the insurer/TPA to authorise the discharge amount. "
        "Pre-auth must be approved and the discharge time recorded. Settlement is a separate request."
    ),
    RequestType.CLAIM_SUBMISSION: (
        "Final claim for settlement: on cashless MAIN, submit after discharge authorisation. "
        "On reimbursement MAIN or PREPOST (CASE-0002/CASE-0003), record discharge and review all "
        "expenses first. The reimbursement amount must equal this claim's assigned expenses."
    ),
    RequestType.QUERY_REPLY: (
        "Answer the insurer/TPA's latest query on this same claim. Enter its payer reference below "
        "and explain the clarification in Note. This continues the original request, not a new claim."
    ),
}


def submit(
    engine: ApiClient,
    case_id: str,
    actor: str,
    action: str,
    parameters: Callable[[], dict[str, Any]],
) -> None:
    """Keep a command key across storage failures; widget reruns alone never execute commands."""
    try:
        params = parameters()
    except DomainError as exc:
        st.error(str(exc))
        return
    signature = digest({"case_id": case_id, "actor": actor, "action": action, "params": params})
    pending = st.session_state.setdefault("pending_commands", {})
    key = pending.setdefault(signature, str(uuid4()))
    try:
        result = (
            engine.create(params, actor, key)
            if action == "create"
            else engine.execute(case_id, action, actor, key, **params)
        )
    except DomainError as exc:
        pending.pop(signature)
        st.session_state["notice"] = ("error", str(exc))
    except OSError as exc:
        st.error(f"Storage error: {exc}. Retry the same action to reuse command key {key}.")
        return
    else:
        pending.pop(signature)
        if isinstance(result, dict) and result.get("status") == RequestStatus.OUTCOME_UNKNOWN:
            st.session_state["notice"] = (
                "error",
                "Outcome unknown. Enter the payer's response below to reconcile; do not resend.",
            )
        else:
            outcome = result
            if isinstance(result, dict):
                outcome = result.get("status", "Recorded")
            elif isinstance(result, list):
                outcome = f"{len(result)} records evaluated"
            st.session_state["notice"] = ("success", f"{label(action)} saved. {outcome}")
    st.rerun()


def facts_form(engine: ApiClient, state: dict[str, Any], actor: str, *, create: bool = False) -> None:
    reference = engine.reference_data()
    facts = state["facts"]
    with st.form("create_case" if create else f"facts_{state['case_id']}"):
        case_id = st.text_input("Case ID", value="" if create else state["case_id"], disabled=not create)
        left, right = st.columns(2)
        with left:
            patients = reference.get("patients", {})
            patient_ids = list(dict.fromkeys([*patients, facts["patient_id"]]))
            patient_id = st.selectbox(
                "Fictional patient",
                patient_ids,
                index=patient_ids.index(facts["patient_id"]),
                format_func=lambda p: named(patients, p),
                disabled=not create,
            )
            policy_ids = list(reference["policies"])
            policy_id = st.selectbox("Policy", policy_ids, index=policy_ids.index(facts["policy_id"]))
            mode = st.selectbox(
                "Claim mode", [m.value for m in ClaimMode], index=list(ClaimMode).index(facts["mode"])
            )
        with right:
            hospitals = list(reference["hospitals"])
            hospital_id = st.selectbox(
                "Hospital",
                hospitals,
                index=hospitals.index(facts["hospital_id"]),
                format_func=lambda h: named(reference["hospitals"], h),
            )
            admission_type = st.selectbox(
                "Admission type",
                [a.value for a in AdmissionType],
                index=list(AdmissionType).index(facts["admission_type"]),
            )
            estimate = st.text_input("Estimate (INR)", value=amount_input(facts["estimate_paise"]))
        st.caption("Times are IST: YYYY-MM-DD HH:MM:SS. Leave unknown times blank; storage stays UTC.")
        timestamps = {}
        columns = st.columns(2)
        for index, field in enumerate(TIMESTAMP_FACTS):
            with columns[index % 2]:
                timestamps[field] = st.text_input(
                    f"{label(field)} (IST)", value=timestamp_input(facts.get(field))
                )
        advised_on = st.text_input("Advised on (YYYY-MM-DD, optional)", value=facts.get("advised_on") or "")
        if not create:
            st.caption("After drafting, only missing admission, discharge or intimation times can be added.")
        if st.form_submit_button("Create case" if create else "Save facts", type="primary"):

            def parameters() -> dict[str, Any]:
                updated = {
                    "patient_id": patient_id,
                    "policy_id": policy_id,
                    "hospital_id": hospital_id,
                    "mode": mode,
                    "admission_type": admission_type,
                    "estimate_paise": paise_input(estimate),
                    "advised_on": advised_on or None,
                    **{k: timestamp_value(v) for k, v in timestamps.items()},
                }
                if create:
                    return {**updated, "case_id": case_id, "expenses": []}
                changes = {k: v for k, v in updated.items() if v != facts.get(k)}
                require(bool(changes), "No facts changed.")
                return {"changes": changes}

            submit(engine, state["case_id"], actor, "create" if create else "update_facts", parameters)


@st.fragment
def draft_request_form(engine: ApiClient, state: dict[str, Any], actor: str) -> None:
    # Selectors outside the form update guidance immediately without submitting or changing case state.
    with st.expander("Draft request"):
        claim_id = st.selectbox("Claim", [c["claim_id"] for c in state["claims"]])
        claim = find_item(state["claims"], "claim_id", claim_id)
        st.caption(f"{claim_id} / {label(claim['kind'])} / {label(claim['status'])}")
        blockers = {kind: draft_blocker(state, claim, kind) for kind in RequestType}
        options = [kind.value for kind, reason in blockers.items() if reason is None]
        key = f"draft_kind_{state['case_id']}_{claim_id}"
        if st.session_state.get(key) not in options:
            st.session_state[key] = options[0] if options else None
        kind = st.selectbox(
            "Request type",
            options,
            key=key,
            disabled=not options,
            placeholder="No applicable request types",
            help="Only types allowed by this claim's stage and recorded prerequisites are shown.",
        )

        active = active_request(state, claim)
        if active:
            next_step = "Review the existing request below instead of creating another."
            if active["status"] == RequestStatus.OUTCOME_UNKNOWN:
                next_step = "Enter the payer's response to reconcile; do not resend."
            elif active["status"] == RequestStatus.SENT:
                next_step = "Wait for the user to enter the payer's response."
            st.warning(f"{active['request_id']} is {label(active['status'])}. {next_step}")
        else:
            for request_type, reason in blockers.items():
                if reason and claim["status"] in SEND_STATES[request_type]:
                    st.warning(f"{request_type.value}: {reason}")
        if kind is None:
            st.info(
                "No new request is available for this claim right now. "
                "Follow any warning above, or review the claim's outcome in Overview."
            )
            return

        st.info(REQUEST_GUIDANCE[RequestType(kind)])
        if kind == RequestType.ENHANCEMENT:
            st.warning("Enter the revised total amount, not just the extra amount needed.")
        with st.form(f"draft_{state['case_id']}_{claim_id}_{kind}"):
            amount = st.text_input("Amount (INR, optional)", help="Blank uses the engine's default amount.")
            note = st.text_area("Note")
            channel = st.selectbox("Mock channel", [c.value for c in Channel])
            reply_to = (
                st.text_input("Reply to payer reference (query replies only)")
                if kind == RequestType.QUERY_REPLY
                else ""
            )
            if st.form_submit_button("Create draft", type="primary"):

                def draft_params() -> dict[str, Any]:
                    params = {"claim_id": claim_id, "request_type": kind, "note": note, "channel": channel}
                    if amount.strip():
                        params["amount_paise"] = paise_input(amount)
                    if reply_to.strip():
                        params["reply_to"] = reply_to.strip()
                    return params

                submit(engine, state["case_id"], actor, "draft", draft_params)


def requests_panel(engine: ApiClient, state: dict[str, Any], actor: str, role: str) -> None:
    table(
        [{**r, **r["payload"]} for r in state["requests"]],
        {
            "request_id": "Request",
            "claim_id": "Claim",
            "type": "Type",
            "status": "Status",
            "amount_paise": "Amount",
            "content_version": "Version",
            "sent_at": "Sent (IST)",
        },
        "No requests. Start with a draft, then review, approve and send separately.",
    )
    staff = role in STAFF_ROLES
    if staff and state["claims"]:
        draft_request_form(engine, state, actor)
    elif staff:
        st.warning("No claim is available for drafting. Correct the blocking case facts in Overview first.")

    if state["requests"]:
        requests = {r["request_id"]: r for r in state["requests"]}
        selected = st.selectbox("Review request", list(requests), key=f"request_{state['case_id']}")
        request = requests[selected]
        st.caption("Review the exact content below before approval. Editing invalidates previous approval.")
        table(
            [{**request, **request["payload"]}],
            {
                "request_id": "Request",
                "status": "Status",
                "amount_paise": "Amount",
                "note": "Note",
                "channel": "Channel",
                "evidence_version": "Evidence version",
                "content_version": "Content version",
            },
        )
        st.caption(f"Content hash: {request['content_hash']}")
        actions = [
            ("approve", "Approve", staff, request["status"] == RequestStatus.DRAFT),
            ("send", "Send to mock payer", staff, request["status"] == RequestStatus.APPROVED),
            ("revoke", "Revoke", staff, request["status"] == RequestStatus.APPROVED),
            ("reject", "Reject draft", staff, request["status"] == RequestStatus.DRAFT),
        ]
        allowed = [(action, title, ready) for action, title, permitted, ready in actions if permitted]
        if allowed:
            for column, (action, title, ready) in zip(st.columns(len(allowed)), allowed, strict=True):
                if column.button(title, disabled=not ready, width="stretch"):
                    submit(engine, state["case_id"], actor, action, lambda: {"request_id": selected})
        if request["status"] == RequestStatus.OUTCOME_UNKNOWN:
            st.warning("Outcome unknown. Enter the payer's response below to reconcile; do not resend.")
        if staff and request["status"] in {RequestStatus.DRAFT, RequestStatus.APPROVED}:
            with (
                st.expander("Edit request"),
                st.form(f"edit_{state['case_id']}_{selected}_{request['content_version']}"),
            ):
                note = st.text_area("Replacement note", value=request["payload"]["note"])
                amount = st.text_input(
                    "Replacement amount (INR)", value=amount_input(request["payload"]["amount_paise"])
                )
                if st.form_submit_button("Save revised draft"):
                    submit(
                        engine,
                        state["case_id"],
                        actor,
                        "edit_request",
                        lambda: {
                            "request_id": selected,
                            "note": note,
                            "amount_paise": paise_input(amount),
                        },
                    )
    st.subheader("Payer responses")
    table(
        state["responses"],
        {
            "external_ref": "Reference",
            "request_id": "Request",
            "type": "Response",
            "amount_paise": "Amount",
            "reason": "Reason",
            "received_at": "Received (IST)",
        },
    )
    pending_requests = [r for r in state["requests"] if r["status"] in AWAITING_PAYER]
    if pending_requests and (staff or role == "MOCK_PAYER"):
        with st.expander("Record payer response"):
            st.caption(
                "Manually transcribe the fictional payer's response. The app does not generate or "
                "predict payer replies."
            )
            with st.form(f"receive_{state['case_id']}"):
                request_id = st.selectbox("Response request", [r["request_id"] for r in pending_requests])
                external_ref = st.text_input("Unique payer reference")
                response_type = st.selectbox(
                    "Response type", [r.value for r in ResponseType if r != ResponseType.TIMEOUT]
                )
                amount = st.text_input("Response amount (INR, optional)")
                reason = st.text_area("Payer reason")
                if st.form_submit_button("Record response"):

                    def response_params() -> dict[str, Any]:
                        response = {
                            "request_id": request_id,
                            "external_ref": external_ref,
                            "type": response_type,
                        }
                        if amount.strip():
                            response["amount_paise"] = paise_input(amount)
                        if reason.strip():
                            response["reason"] = reason
                        return {"response": response}

                    submit(engine, state["case_id"], actor, "receive", response_params)


def expenses_panel(engine: ApiClient, state: dict[str, Any], actor: str, role: str) -> None:
    table(
        state["expenses"],
        {
            "expense_id": "Expense",
            "service_date": "Service date",
            "description": "Description",
            "amount_paise": "Amount",
            "timing": "Timing",
            "encounter_id": "Encounter",
            "relation": "Review",
            "claim_id": "Claim",
            "excluded": "Excluded",
        },
    )
    if role not in STAFF_ROLES:
        return
    if state["expenses"]:
        with st.expander("Review expense"), st.form(f"review_{state['case_id']}"):
            expense_id = st.selectbox("Expense", [e["expense_id"] for e in state["expenses"]])
            decision = st.radio("Decision", [d.value for d in ReviewDecision], horizontal=True)
            reason = st.text_input("Review reason")
            if st.form_submit_button("Save review"):
                submit(
                    engine,
                    state["case_id"],
                    actor,
                    "review_expense",
                    lambda: {"expense_id": expense_id, "decision": decision, "reason": reason},
                )
    with st.expander("Add expense"), st.form(f"expense_{state['case_id']}"):
        expense_id = st.text_input("New expense ID")
        service_date = st.text_input("Service date (YYYY-MM-DD)")
        description = st.text_input("Description")
        amount = st.text_input("Expense amount (INR)")
        if st.form_submit_button("Add expense"):
            submit(
                engine,
                state["case_id"],
                actor,
                "add_expense",
                lambda: {
                    "expense": {
                        "expense_id": expense_id,
                        "service_date": service_date,
                        "description": description,
                        "amount_paise": paise_input(amount),
                    }
                },
            )


def documents_panel(engine: ApiClient, state: dict[str, Any], actor: str, role: str) -> None:
    st.caption("Upload a fictional UTF-8 text file or text-layer PDF. Scanned PDFs need manual entry.")
    if role in STAFF_ROLES:
        uploaded = st.file_uploader(
            "Upload bill, receipt, estimate, report or supporting document",
            type=["txt", "pdf"],
            key=f"upload_{state['case_id']}",
        )
        if uploaded and st.button("Extract document fields", key=f"process_{state['case_id']}"):
            content = uploaded.getvalue()
            signature = hashlib.sha256(
                f"{state['case_id']}:{actor}:{hashlib.sha256(content).hexdigest()}".encode()
            ).hexdigest()
            pending = st.session_state.setdefault("pending_document_uploads", {})
            key = pending.setdefault(signature, uuid4().hex)
            try:
                result = engine.upload_document(state["case_id"], uploaded.name, content, actor, key)
            except DomainError as exc:
                pending.pop(signature, None)
                st.error(str(exc))
            except OSError as exc:
                st.error(f"Upload outcome may be unknown. Retry to reuse command key {key}: {exc}")
            else:
                pending.pop(signature, None)
                if result.get("status") == "DUPLICATE":
                    st.session_state["notice"] = (
                        "success",
                        f"Duplicate content; existing document {result['document_id']} was kept.",
                    )
                else:
                    doc = result["document"]
                    st.session_state["notice"] = (
                        "success",
                        f"Document stored with status {doc['status']}.",
                    )
                st.rerun()

    documents = state["documents"]
    if not documents:
        st.caption("No documents uploaded yet.")
        return
    for document in documents:
        with st.expander(
            f"{document['document_id']} · {document.get('filename', 'metadata only')} · "
            f"{document.get('status', 'REGISTERED')}"
        ):
            st.caption(
                f"Type: {label(document['doc_type'])}"
                + (
                    f" · Suggested type: {label(document['suggested_doc_type'])}"
                    if document.get("suggested_doc_type")
                    else ""
                )
                + f" · SHA-256: {document['checksum']}"
            )
            if document.get("extraction_error"):
                st.error(document["extraction_error"])
                if role in STAFF_ROLES and document.get("status") == "EXTRACTION_FAILED":
                    retry_key = f"document_retry_{document['document_id']}"
                    if st.button("Retry extraction", key=retry_key):
                        retries = st.session_state.setdefault("pending_document_retries", {})
                        command_key = retries.setdefault(document["document_id"], uuid4().hex)
                        try:
                            engine.retry_document_extraction(
                                state["case_id"], document["document_id"], actor, command_key
                            )
                        except DomainError as exc:
                            retries.pop(document["document_id"], None)
                            st.error(str(exc))
                        except OSError as exc:
                            st.error(str(exc))
                        else:
                            retries.pop(document["document_id"], None)
                            st.session_state["notice"] = ("success", "Extraction completed.")
                            st.rerun()
            for finding in document.get("findings", []):
                detail = finding.get(
                    "message",
                    f"{finding.get('field', 'Evidence')} conflict"
                    + (f" with {finding.get('document_id')}" if finding.get("document_id") else ""),
                )
                st.warning(f"{finding['rule_id']}: {detail}")
            extraction = document.get("extraction") or {}
            for field in extraction.get("fields", []):
                candidates = field["candidates"]
                st.markdown(f"**{label(field['field'])} — {label(field['status'])}**")
                for candidate in candidates:
                    confidence = candidate.get("confidence")
                    candidate_value = candidate.get("value")
                    st.write(
                        f"Value: {candidate_value if candidate_value is not None else 'Unknown'} · "
                        f"Page: {candidate.get('source_page') or '-'} · "
                        f"Confidence: {confidence if confidence is not None else '-'}"
                    )
                    if candidate.get("source_quote"):
                        st.code(candidate["source_quote"])
            document_type_source = extraction.get("document_type", {})
            if document_type_source.get("source_quote"):
                st.caption(
                    f"Type proposal source, page {document_type_source['source_page']}: "
                    f"{document_type_source['source_quote']}"
                )
            if document.get("reviewed_fields"):
                st.subheader("Reviewed facts")
                reviewed_rows = []
                for reviewed in document["reviewed_fields"]:
                    row = dict(reviewed)
                    if row["field"] in {"total_amount", "deduction_amount"} and isinstance(
                        row["value"], int
                    ):
                        row["value"] = money(row["value"])
                    reviewed_rows.append(row)
                table(
                    reviewed_rows,
                    {
                        "field": "Field",
                        "value": "Accepted value",
                        "source": "Source",
                        "source_page": "Page",
                        "source_quote": "Evidence quote",
                        "corrected": "Corrected",
                    },
                )
            if document.get("stored_path"):
                try:
                    original = engine.document_original(state["case_id"], document["document_id"])
                except (DomainError, OSError) as exc:
                    st.error(f"Original is unavailable: {exc}")
                else:
                    st.download_button(
                        "Download original",
                        original,
                        file_name=document["filename"],
                        key=f"download_{document['document_id']}",
                    )
                if role in STAFF_ROLES and document.get("page_count"):
                    page_numbers = sorted(
                        {
                            candidate["source_page"]
                            for field in extraction.get("fields", [])
                            for candidate in field["candidates"]
                            if candidate.get("source_page")
                        }
                    )
                    type_page = extraction.get("document_type", {}).get("source_page")
                    if type_page:
                        page_numbers = sorted({*page_numbers, type_page})
                    for page_number in page_numbers:
                        with st.expander(f"Source page {page_number}"):
                            try:
                                page = engine.document_page(
                                    state["case_id"], document["document_id"], page_number
                                )
                            except (DomainError, OSError) as exc:
                                st.error(str(exc))
                            else:
                                st.text(page["text"] or "No text layer on this page.")
            if role in STAFF_ROLES and document.get("status") not in {"REVIEWED", "REJECTED"}:
                _document_review_form(engine, state, document, actor)


def _document_review_form(
    engine: ApiClient, state: dict[str, Any], document: dict[str, Any], actor: str
) -> None:
    suggested = document.get("suggested_doc_type") or document["doc_type"]
    types = [kind.value for kind in DocumentType]
    type_index = types.index(suggested) if suggested in types else types.index(DocumentType.OTHER)
    defaults: dict[str, Any] = {}
    for field in (document.get("extraction") or {}).get("fields", []):
        if field["status"] == "SUPPORTED" and len(field["candidates"]) == 1:
            defaults[field["field"]] = field["candidates"][0]["value"]
    with st.form(f"review_document_{document['document_id']}"):
        doc_type = st.selectbox(
            "Confirm document type",
            types,
            index=type_index,
            key=f"type_{document['document_id']}",
        )
        st.caption("Edit this JSON object to correct fields; remove a key to reject that proposal.")
        values = st.text_area(
            "Fields to accept (JSON)",
            value=json.dumps(defaults, indent=2, ensure_ascii=False),
            height=150,
            key=f"fields_{document['document_id']}",
        )
        note = st.text_input("Review note (optional)", key=f"note_{document['document_id']}")
        if st.form_submit_button("Save reviewed fields"):
            try:
                accepted = json.loads(values)
                if not isinstance(accepted, dict):
                    raise DomainError("Fields must be a JSON object mapping names to values.")
            except json.JSONDecodeError as exc:
                st.error(f"Invalid JSON: {exc.msg}.")
            except DomainError as exc:
                st.error(str(exc))
            else:
                params: dict[str, Any] = {
                    "document_id": document["document_id"],
                    "doc_type": doc_type,
                    "accepted_fields": accepted,
                }
                if note:
                    params["note"] = note
                submit(
                    engine,
                    state["case_id"],
                    actor,
                    "review_document",
                    lambda: params,
                )


def resolution_forms(engine: ApiClient, state: dict[str, Any], actor: str) -> None:
    issues = [i for i in state["issues"] if not i["resolved"]]
    if issues:
        with st.expander("Resolve an issue"):
            st.caption("Warnings may be acknowledged. Blocking facts and payer timeouts need correction.")
            with st.form(f"issue_{state['case_id']}"):
                issue_id = st.selectbox("Issue", [i["issue_id"] for i in issues])
                reason = st.text_input("Resolution reason")
                if st.form_submit_button("Resolve issue"):
                    submit(
                        engine,
                        state["case_id"],
                        actor,
                        "resolve_issue",
                        lambda: {"issue_id": issue_id, "reason": reason},
                    )
    if state["claims"]:
        with st.expander("Close or convert a claim"), st.form(f"claim_{state['case_id']}"):
            claim_id = st.selectbox("Target claim", [c["claim_id"] for c in state["claims"]])
            action = st.selectbox("Claim action", ["close", "convert"], format_func=label)
            reason = st.text_input("Claim action reason")
            if st.form_submit_button("Apply claim action"):
                submit(
                    engine, state["case_id"], actor, action, lambda: {"claim_id": claim_id, "reason": reason}
                )
