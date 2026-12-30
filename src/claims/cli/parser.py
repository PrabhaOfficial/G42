"""Argument parsing only; no business logic."""

import argparse
from pathlib import Path

from claims.config import WORKING_DIR
from claims.domain.constants import Channel, RequestType, ReviewDecision

CASE_QUERIES = ("show", "history", "replay", "tick")
REQUEST_ACTIONS = ("approve", "reject", "revoke", "send", "edit-request")
CLAIM_ACTIONS = ("convert", "close")


def build_parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="claims", description="Fictional health claims lab (Python, local JSON, optional AI connector)."
    )
    root.add_argument(
        "--working-dir", type=Path, default=WORKING_DIR, help="Separate writable data directory"
    )
    root.add_argument("--now", help="Inject a timezone-aware clock, e.g. 2026-03-10T03:00:00Z")
    root.add_argument("--actor", default="desk", help="Demo role identity: desk, supervisor, system, payer")
    root.add_argument("--key", help="Idempotency key for a command retry (default: new UUID)")
    root.add_argument("--json", action="store_true", help="Raw JSON output with UTC timestamps")
    commands = root.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="Load fixtures on first use; preserve existing working data")
    init.add_argument(
        "--reset", action="store_true", help="Replace working database with fresh mock fixtures"
    )
    init.add_argument("--yes", action="store_true", help="Confirm discarding working changes")
    commands.add_parser("list", help="List cases")
    commands.add_parser("scenarios", help="List fixture descriptions and fixed demo clocks")
    for name in CASE_QUERIES:
        commands.add_parser(name).add_argument("case_id")

    create = commands.add_parser("create")
    create.add_argument("file", type=Path, help="JSON case facts")
    _case_file(commands, "update-facts", "JSON object containing changed facts")
    _case_file(commands, "add-expense", "JSON expense: expense_id, service_date, amount_paise, description")
    _case_file(commands, "add-document", "JSON metadata: document_id, doc_type, checksum")
    _case_file(commands, "receive", "JSON payer response manually transcribed by a user")

    review = commands.add_parser("review-expense")
    review.add_argument("case_id")
    review.add_argument("expense_id")
    review.add_argument("decision", choices=list(ReviewDecision))
    review.add_argument("--reason", required=True)

    draft = commands.add_parser("draft")
    draft.add_argument("case_id")
    draft.add_argument("claim_id")
    draft.add_argument("request_type", choices=list(RequestType))
    draft.add_argument("--amount-paise", type=int)
    draft.add_argument("--note", default="")
    draft.add_argument("--channel", default=Channel.MOCK_PORTAL.value, choices=list(Channel))
    draft.add_argument("--reply-to")

    for name in REQUEST_ACTIONS:
        sub = commands.add_parser(name)
        sub.add_argument("case_id")
        sub.add_argument("request_id")
        if name == "edit-request":
            sub.add_argument("--note", required=True)
            sub.add_argument("--amount-paise", type=int)

    for name in CLAIM_ACTIONS:
        sub = commands.add_parser(name)
        sub.add_argument("case_id")
        sub.add_argument("claim_id")
        sub.add_argument("--reason", required=True)

    resolve = commands.add_parser("resolve-issue")
    resolve.add_argument("case_id")
    resolve.add_argument("issue_id")
    resolve.add_argument("--reason", required=True)

    ai_config = commands.add_parser("ai-config", help="Show the selected AI profile (never the API key)")
    ai_check = commands.add_parser("ai-check", help="Send a tiny request to confirm the AI connection")
    for sub in (ai_config, ai_check):
        sub.add_argument(
            "--profile", help="Profile in config\\ai.toml (default: CLAIMS_AI_PROFILE or active)"
        )
    ai_check.add_argument("--image", type=Path, help="Optional PNG/JPEG/WebP to confirm image reading")
    return root


def _case_file(
    commands: "argparse._SubParsersAction[argparse.ArgumentParser]", name: str, help_text: str
) -> None:
    sub = commands.add_parser(name)
    sub.add_argument("case_id")
    sub.add_argument("file", type=Path, help=help_text)
