"""Minimalist local claims desk. Presentation only; it calls the FastAPI layer for all data."""

import argparse
import os
from datetime import datetime

import streamlit as st

from claims.domain.clock import IST, Clock, format_utc, parse_timestamp, to_ist_display
from claims.domain.constants import STAFF_ROLES, CaseStatus
from claims.domain.errors import DomainError
from claims.ui.actions import (
    documents_panel,
    expenses_panel,
    facts_form,
    requests_panel,
    resolution_forms,
    submit,
)
from claims.ui.client import API_URL_ENV, DEFAULT_API_URL, ApiClient
from claims.ui.presentation import label, money, named, table


def reset_working_data(engine: ApiClient) -> None:
    try:
        engine.initialize(reset=True)
    except (DomainError, OSError) as exc:
        st.session_state["notice"] = ("error", str(exc))
    else:
        st.session_state.clear()
        st.session_state["reset_confirm"] = False
        st.session_state["notice"] = ("success", "Fresh mock cases loaded into working storage.")


def workspace(engine: ApiClient) -> None:
    st.markdown(
        """
        <style>
        [data-testid="stAppViewBlockContainer"] {
            padding-top: 0.75rem;
            padding-bottom: 6rem;
        }
        [data-testid="stVerticalBlock"] { gap: 0.55rem; }
        [data-testid="stHorizontalBlock"] { gap: 0.75rem; }
        [data-testid="stMarkdownContainer"] h1 {
            font-size: 1.65rem;
            margin: 0 0 0.1rem;
        }
        [data-testid="stMarkdownContainer"] h2 {
            font-size: 1.2rem;
            margin: 0.35rem 0 0.15rem;
        }
        [data-testid="stMarkdownContainer"] h3 {
            font-size: 1.05rem;
            margin: 0.25rem 0 0.1rem;
        }
        [data-testid="stCaptionContainer"] { margin-bottom: 0; }
        [data-testid="stMetric"] {
            padding: 0.45rem 0.7rem;
            border-radius: 0.5rem;
            background: #f5f7f8;
        }
        [data-testid="stMetricLabel"] p { font-size: 0.78rem; }
        [data-testid="stMetricValue"] { font-size: 1.35rem; }
        [data-testid="stTabs"] [role="tab"] { padding: 0.4rem 0.65rem; }
        [data-testid="stExpander"] details summary { padding: 0.45rem 0.65rem; }
        [data-testid="stButton"] button { min-height: 2.25rem; padding: 0.35rem 0.7rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.title("Claim desk")
    st.caption(
        "FICTIONAL DATA ONLY / INDIA / MILESTONES 1 + 2 | Local demo; extraction requires a configured "
        "AI model and staff review."
    )
    engine.initialize()
    cases = engine.list_cases()
    reference = engine.reference_data()
    scenarios = {s["case_id"]: s for s in engine.list_scenarios()}
    notice = st.session_state.pop("notice", None)
    if notice:
        if notice[0] == "error":
            st.error(notice[1])
        else:
            st.success(notice[1])

    with st.sidebar:
        st.header("Workspace")
        actor = st.selectbox(
            "Demo actor",
            list(reference["users"]),
            format_func=lambda a: f"{a} / {label(reference['users'][a])}",
        )
        role = reference["users"][actor]
        st.caption("Role simulation, not authentication. Keep this app on your own machine.")
        search = st.text_input("Find a case", placeholder="ID, scenario or status")
        filtered = [
            case
            for case in cases
            if search.casefold()
            in (
                f"{case['case_id']} {case['path']} {case['status']} "
                f"{scenarios.get(case['case_id'], {}).get('title', '')}"
            ).casefold()
        ]
        case_ids = [c["case_id"] for c in filtered]
        if st.session_state.get("selected_case") not in case_ids:
            st.session_state["selected_case"] = case_ids[0] if case_ids else None
        selected = st.selectbox("Case", case_ids, key="selected_case")
        st.button("Refresh", width="stretch")
        with st.expander("Working data"):
            st.caption(engine.database_path())
            st.caption(f"API: {engine.base_url} ([docs]({engine.base_url}/docs))")
            st.caption("Opening the UI preserves existing data.")
            if role in STAFF_ROLES:
                st.caption("Reset discards this working run only.")
                confirm = st.checkbox("Discard working changes and reload mock data", key="reset_confirm")
                st.button(
                    "Reset working data",
                    disabled=not confirm,
                    on_click=reset_working_data,
                    args=(engine,),
                )

    metrics = st.columns(4)
    metrics[0].metric("Cases", len(cases))
    metrics[1].metric("Needs attention", sum(c["status"] == CaseStatus.NEEDS_ATTENTION for c in cases))
    metrics[2].metric("Waiting on payer", sum(c["status"] == CaseStatus.WAITING_ON_PAYER for c in cases))
    metrics[3].metric("Closed", sum(c["status"] == CaseStatus.CLOSED for c in cases))
    if not selected:
        st.info("No cases match. Clear the search to return to your cases.")
        return

    state = engine.get(selected)
    history = engine.history(selected)
    latest = history[-1]["occurred_at"]
    with st.sidebar:
        st.divider()
        clock_mode = st.selectbox("Clock", ["Demo / last event", "Custom IST", "Current time"])
        if clock_mode == "Custom IST":
            default_time = parse_timestamp(latest).astimezone(IST)
            day = st.date_input("Action date (IST)", value=default_time.date(), key=f"day_{selected}")
            time = st.time_input(
                "Action time (IST)", value=default_time.time(), step=60, key=f"time_{selected}"
            )
            engine.clock = Clock(format_utc(datetime.combine(day, time, tzinfo=IST)))
        elif clock_mode == "Demo / last event":
            engine.clock = Clock(latest)
        st.caption(f"Action time: {to_ist_display(engine.clock.now())}")
        st.caption(
            "Demo time is frozen at the last event. Change it to advance deadlines or record discharge."
        )

    st.divider()
    st.subheader(selected)
    st.caption(scenarios.get(selected, {}).get("title", "Custom fictional case"))
    st.caption(f"{label(state['path'])}  /  {label(state['summary_status'])}  /  All times shown in IST")
    overview, requests, expenses, documents, audit = st.tabs(
        ["Overview", "Requests", "Expenses", "Documents", "History"]
    )
    with overview:
        left, right = st.columns(2)
        left.metric("Estimated amount", money(state["facts"]["estimate_paise"]))
        right.metric("Settled amount", money(sum(c["settled_paise"] for c in state["claims"])))
        table(
            [
                {
                    **state["facts"],
                    "patient_id": named(reference.get("patients", {}), state["facts"]["patient_id"]),
                    "hospital_id": named(reference["hospitals"], state["facts"]["hospital_id"]),
                }
            ],
            {
                "patient_id": "Patient",
                "policy_id": "Policy",
                "hospital_id": "Hospital",
                "admission_type": "Admission",
                "admitted_at": "Admitted (IST)",
                "discharged_at": "Discharged (IST)",
            },
        )
        st.subheader("Claims")
        table(
            state["claims"],
            {
                "claim_id": "Claim",
                "kind": "Kind",
                "status": "Status",
                "approved_paise": "Authorized",
                "settled_paise": "Settled",
            },
        )
        st.subheader("Open issues")
        table(
            [i for i in state["issues"] if not i["resolved"]],
            {"issue_id": "Issue", "severity": "Severity", "code": "Code", "message": "Details"},
            "No open issues.",
        )
        st.subheader("Deadlines")
        table(
            state["deadlines"],
            {
                "type": "Deadline",
                "status": "Status",
                "due_at": "Due (IST)",
                "completed_at": "Completed (IST)",
            },
        )
        if (role in STAFF_ROLES or role == "SYSTEM") and st.button("Evaluate deadlines"):
            submit(engine, selected, actor, "tick", lambda: {})
        if role in STAFF_ROLES:
            with st.expander("Edit case facts / record discharge"):
                facts_form(engine, state, actor)
            resolution_forms(engine, state, actor)
        with st.expander("Teaching rules"):
            st.caption(state["rule_set_id"])
            st.write(reference["rules"][state["rule_set_id"]])
    with requests:
        requests_panel(engine, state, actor, role)
    with expenses:
        expenses_panel(engine, state, actor, role)
    with documents:
        documents_panel(engine, state, actor, role)
    with audit:
        st.caption("Append-only event history. Storage is UTC; this view is IST.")
        table(
            list(reversed(history)),
            {
                "event_id": "Event",
                "occurred_at": "Time (IST)",
                "action": "Action",
                "actor": "Actor",
                "error": "Error",
                "key": "Command key",
            },
        )
        st.subheader("Approval history")
        table(
            state["approvals"],
            {
                "request_id": "Request",
                "decision": "Decision",
                "reviewer": "Reviewer",
                "content_version": "Version",
                "decided_at": "Time (IST)",
            },
        )
        if st.button("Verify replay"):
            result = engine.verify_replay(selected)
            st.success(f"Replay matches saved state ({result['events']} events).")
    if role in STAFF_ROLES:
        st.divider()
        with st.expander("Create a new fictional case"):
            st.caption("Uses this case's facts as a starting point; existing expenses are not copied.")
            facts_form(engine, state, actor, create=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default=os.environ.get(API_URL_ENV) or DEFAULT_API_URL)
    args = parser.parse_args(argv)
    st.set_page_config(page_title="Claim desk", layout="wide", initial_sidebar_state="expanded")
    try:
        with ApiClient(args.api_url) as client:
            workspace(client)
    except (DomainError, OSError) as exc:
        st.error(str(exc))
        st.info("Working data was not reset. Correct the input or storage/API problem, then refresh.")


if __name__ == "__main__":
    main()
