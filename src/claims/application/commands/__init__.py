"""Command registry: one place declaring each command's handler, parameters and permitted roles."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from claims.application.commands import claims, documents, expenses, facts, monitoring, payer, requests
from claims.application.context import CommandContext
from claims.domain.constants import STAFF_ROLES, Role
from claims.domain.errors import require

Handler = Callable[[CommandContext], Any]

TEXT_PARAMS: Final = (
    "claim_id",
    "request_id",
    "expense_id",
    "issue_id",
    "request_type",
    "decision",
    "reason",
    "note",
    "channel",
    "reply_to",
    "document_id",
)


@dataclass(frozen=True, slots=True)
class CommandSpec:
    handler: Handler
    required: frozenset[str] = frozenset()
    optional: frozenset[str] = frozenset()
    roles: frozenset[Role] = STAFF_ROLES

    def validate(self, name: str, params: dict[str, Any]) -> None:
        keys = params.keys()
        require(
            self.required <= keys and keys <= self.required | self.optional,
            f"{name} requires {sorted(self.required)}; optional: {sorted(self.optional)}.",
        )
        for key in TEXT_PARAMS:
            if key in params:
                require(isinstance(params[key], str), f"{key} must be text.")


def _spec(
    handler: Handler,
    required: set[str] | None = None,
    optional: set[str] | None = None,
    roles: frozenset[Role] = STAFF_ROLES,
) -> CommandSpec:
    return CommandSpec(handler, frozenset(required or ()), frozenset(optional or ()), roles)


_REQUEST = {"request_id"}
_PAYER_OR_STAFF = STAFF_ROLES | {Role.MOCK_PAYER}

COMMANDS: Final[dict[str, CommandSpec]] = {
    "update_facts": _spec(facts.update_facts, {"changes"}),
    "add_expense": _spec(expenses.add_expense, {"expense"}),
    "review_expense": _spec(expenses.review_expense, {"expense_id", "decision", "reason"}),
    "add_document": _spec(documents.add_document, {"document"}),
    "set_document_extraction": _spec(
        documents.set_document_extraction, {"document_id", "extraction", "findings"}
    ),
    "review_document": _spec(
        documents.review_document, {"document_id", "accepted_fields"}, {"note", "doc_type"}
    ),
    "draft": _spec(
        requests.draft_request, {"claim_id", "request_type"}, {"amount_paise", "note", "channel", "reply_to"}
    ),
    "edit_request": _spec(requests.edit_request, {"request_id", "note"}, {"amount_paise"}),
    "approve": _spec(requests.approve_request, _REQUEST),
    "reject": _spec(requests.reject_request, _REQUEST),
    "revoke": _spec(requests.revoke_approval, _REQUEST),
    "send": _spec(requests.send_request, _REQUEST),
    "receive": _spec(payer.receive_response, {"response"}, roles=_PAYER_OR_STAFF),
    "tick": _spec(monitoring.tick, roles=STAFF_ROLES | {Role.SYSTEM}),
    "resolve_issue": _spec(monitoring.resolve_issue, {"issue_id", "reason"}),
    "convert": _spec(claims.convert_to_reimbursement, {"claim_id", "reason"}),
    "close": _spec(claims.close_claim, {"claim_id", "reason"}),
}
