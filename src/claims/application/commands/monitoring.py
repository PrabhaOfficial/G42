"""Explicit deadline evaluation and issue resolution."""

from typing import Any

from claims.application.context import CommandContext
from claims.domain.case_state import find_item, resolve
from claims.domain.constants import Severity
from claims.domain.deadlines import evaluate_deadlines
from claims.domain.errors import require
from claims.domain.validation import require_text


def tick(ctx: CommandContext) -> list[dict[str, Any]]:
    return evaluate_deadlines(ctx.state, ctx.now)


def resolve_issue(ctx: CommandContext) -> str:
    issue = find_item(ctx.state["issues"], "issue_id", ctx.params["issue_id"])
    require(issue["severity"] != Severity.BLOCKING, "Fix blocking facts; they cannot be waived.")
    reason = require_text(ctx.params.get("reason"), "Resolution reason required.")
    resolve(issue, ctx.now, reason, resolved_by=ctx.actor)
    issue_id: str = issue["issue_id"]
    return issue_id
