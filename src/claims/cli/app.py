"""CLI composition root: wire infrastructure to the engine and map arguments to commands."""

import argparse
import sys
import uuid
from typing import Any, Final

from claims.application.engine import ClaimEngine
from claims.application.model_check import check_model
from claims.application.ports import LanguageModelError
from claims.cli.parser import build_parser
from claims.cli.presenter import render
from claims.domain.clock import Clock
from claims.domain.constants import RequestStatus
from claims.domain.errors import DomainError, require
from claims.infrastructure.ai import build_language_model, load_ai_settings, load_image
from claims.infrastructure.json_codec import read_json
from claims.infrastructure.json_store import JsonStore

# CLI commands whose JSON file argument becomes this engine parameter.
FILE_PARAMS: Final = {
    "update-facts": "changes",
    "add-expense": "expense",
    "add-document": "document",
    "receive": "response",
}
GLOBAL_ARGS: Final = frozenset({"command", "working_dir", "now", "actor", "key", "json", "case_id", "file"})
AI_COMMANDS: Final = frozenset({"ai-config", "ai-check"})


def run_ai(args: argparse.Namespace) -> Any:
    settings = load_ai_settings(profile=args.profile)
    if args.command == "ai-config":
        return settings.describe()
    image = load_image(args.image) if args.image else None
    return {"settings": settings.describe(), "check": check_model(build_language_model(settings), image)}


def run(args: argparse.Namespace) -> Any:
    if args.command in AI_COMMANDS:
        return run_ai(args)
    engine = ClaimEngine(JsonStore(args.working_dir), Clock(args.now))
    command: str = args.command
    key = args.key or str(uuid.uuid4())

    if command == "init":
        require(not args.reset or args.yes, "Reset discards working changes. Use init --reset --yes.")
        changed = engine.initialize(args.reset)
        return {"status": "INITIALIZED" if changed else "PRESERVED", "database": str(engine.store.path)}
    if command == "scenarios":
        return engine.list_scenarios()
    if command == "list":
        return engine.list_cases()
    if command == "show":
        return engine.get(args.case_id)
    if command == "history":
        return engine.history(args.case_id)
    if command == "replay":
        engine.get(args.case_id)
        return engine.verify_replay(args.case_id)
    if command == "create":
        return {"case_id": engine.create(read_json(args.file), args.actor, key)}

    params = {k: v for k, v in vars(args).items() if k not in GLOBAL_ARGS and v is not None}
    if command in FILE_PARAMS:
        params[FILE_PARAMS[command]] = read_json(args.file)
    result = engine.execute(args.case_id, command.replace("-", "_"), args.actor, key, **params)
    # A timeout is persisted but is not reported as a successful command.
    require(
        not isinstance(result, dict) or result.get("status") != RequestStatus.OUTCOME_UNKNOWN,
        "Outcome unknown: manually enter the payer's response to reconcile; do not resend.",
    )
    return {"key": key, "result": result}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        print(render(run(args), raw=args.json))
        return 0
    except (DomainError, LanguageModelError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
