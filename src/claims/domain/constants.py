"""Domain vocabulary and workflow tables.

``StrEnum`` members compare equal to, and serialize as, their plain string values, so they
round-trip through JSON storage unchanged.
"""

from enum import StrEnum
from typing import Final


class Role(StrEnum):
    DESK_STAFF = "DESK_STAFF"
    SUPERVISOR = "SUPERVISOR"
    SYSTEM = "SYSTEM"
    MOCK_PAYER = "MOCK_PAYER"


class ClaimMode(StrEnum):
    CASHLESS = "CASHLESS"
    REIMBURSEMENT = "REIMBURSEMENT"
    UNDETERMINED = "UNDETERMINED"


class AdmissionType(StrEnum):
    PLANNED = "PLANNED"
    EMERGENCY = "EMERGENCY"
    DAY_CARE = "DAY_CARE"


class ClaimId(StrEnum):
    """Claim IDs are local to a case."""

    MAIN = "MAIN"
    PREPOST = "PREPOST"
    REIMBURSEMENT = "REIMBURSEMENT"


class ClaimKind(StrEnum):
    MAIN_CASHLESS = "MAIN_CASHLESS"
    MAIN_REIMBURSEMENT = "MAIN_REIMBURSEMENT"
    SUPPLEMENTARY_PRE_POST = "SUPPLEMENTARY_PRE_POST"


class ClaimStatus(StrEnum):
    PREAUTH_DRAFT = "PREAUTH_DRAFT"
    PREAUTH_SUBMITTED = "PREAUTH_SUBMITTED"
    PREAUTH_QUERY = "PREAUTH_QUERY"
    PREAUTH_APPROVED = "PREAUTH_APPROVED"
    PREAUTH_DENIED = "PREAUTH_DENIED"
    ENHANCEMENT_SUBMITTED = "ENHANCEMENT_SUBMITTED"
    ENHANCEMENT_QUERY = "ENHANCEMENT_QUERY"
    DISCHARGE_AUTH_SUBMITTED = "DISCHARGE_AUTH_SUBMITTED"
    DISCHARGE_QUERY = "DISCHARGE_QUERY"
    DISCHARGE_DENIED = "DISCHARGE_DENIED"
    FINAL_APPROVED = "FINAL_APPROVED"
    COLLECTING = "COLLECTING"
    SUBMITTED = "SUBMITTED"
    CLAIM_QUERY = "CLAIM_QUERY"
    SETTLED = "SETTLED"
    PARTIALLY_SETTLED = "PARTIALLY_SETTLED"
    REJECTED = "REJECTED"
    CLOSED = "CLOSED"
    CONVERTED_TO_REIMBURSEMENT = "CONVERTED_TO_REIMBURSEMENT"


class RequestType(StrEnum):
    PREAUTH = "PREAUTH"
    ENHANCEMENT = "ENHANCEMENT"
    DISCHARGE_AUTH = "DISCHARGE_AUTH"
    CLAIM_SUBMISSION = "CLAIM_SUBMISSION"
    QUERY_REPLY = "QUERY_REPLY"


class RequestStatus(StrEnum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    SENT = "SENT"
    RESPONDED = "RESPONDED"
    OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"
    CANCELLED = "CANCELLED"


class Channel(StrEnum):
    """Labels on one local mock transport; none is a real integration."""

    MOCK_PORTAL = "MOCK_PORTAL"
    MOCK_EMAIL = "MOCK_EMAIL"
    MOCK_NHCX = "MOCK_NHCX"


class ResponseType(StrEnum):
    QUERY = "QUERY"
    APPROVED = "APPROVED"
    PARTIALLY_APPROVED = "PARTIALLY_APPROVED"
    DENIED = "DENIED"
    SETTLED = "SETTLED"
    PARTIALLY_SETTLED = "PARTIALLY_SETTLED"
    REJECTED = "REJECTED"
    TIMEOUT = "TIMEOUT"


class ApprovalDecision(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    REVOKE = "REVOKE"


class ExpenseTiming(StrEnum):
    PRE_HOSP = "PRE_HOSP"
    INPATIENT = "INPATIENT"
    POST_HOSP = "POST_HOSP"
    OUTSIDE_WINDOW = "OUTSIDE_WINDOW"
    UNDETERMINED = "UNDETERMINED"


class ExpenseRelation(StrEnum):
    PROPOSED = "PROPOSED"
    STAFF_CONFIRMED = "STAFF_CONFIRMED"
    STAFF_REJECTED = "STAFF_REJECTED"


class ReviewDecision(StrEnum):
    CONFIRM = "CONFIRM"
    EXCLUDE = "EXCLUDE"


class DocumentType(StrEnum):
    BILL = "BILL"
    RECEIPT = "RECEIPT"
    LAB_REPORT = "LAB_REPORT"
    PRESCRIPTION = "PRESCRIPTION"
    DISCHARGE_SUMMARY = "DISCHARGE_SUMMARY"
    ESTIMATE = "ESTIMATE"
    PAYER_LETTER = "PAYER_LETTER"
    OTHER = "OTHER"


class DeadlineType(StrEnum):
    INTIMATION = "INTIMATION"
    REIMBURSEMENT_SUBMISSION = "REIMBURSEMENT_SUBMISSION"
    PRE_POST_SUBMISSION = "PRE_POST_SUBMISSION"
    CASHLESS_DECISION = "CASHLESS_DECISION"
    DISCHARGE_AUTH = "DISCHARGE_AUTH"
    QUERY_RESPONSE = "QUERY_RESPONSE"


class DeadlineStatus(StrEnum):
    OPEN = "OPEN"
    MET = "MET"
    BREACHED = "BREACHED"
    CANCELLED = "CANCELLED"


class Party(StrEnum):
    PATIENT = "PATIENT"
    HOSPITAL = "HOSPITAL"
    PAYER = "PAYER"


class Severity(StrEnum):
    WARNING = "WARNING"
    BLOCKING = "BLOCKING"


class IssueCode(StrEnum):
    MISSING_FACT = "MISSING_FACT"
    POLICY_INACTIVE = "POLICY_INACTIVE"
    DATE_CONFLICT = "DATE_CONFLICT"
    PATH_UNCLEAR = "PATH_UNCLEAR"
    NOT_IN_NETWORK = "NOT_IN_NETWORK"
    OUTSIDE_WINDOW = "OUTSIDE_WINDOW"
    UNDETERMINED = "UNDETERMINED"
    DUPLICATE = "DUPLICATE"
    DEADLINE_NEAR = "DEADLINE_NEAR"
    DEADLINE_BREACHED = "DEADLINE_BREACHED"
    PAYER_TIMEOUT = "PAYER_TIMEOUT"
    PAYER_REVIEW = "PAYER_REVIEW"
    COMMAND_REJECTED = "COMMAND_REJECTED"


class CaseStatus(StrEnum):
    OPEN = "OPEN"
    NEEDS_ATTENTION = "NEEDS_ATTENTION"
    WAITING_ON_PAYER = "WAITING_ON_PAYER"
    CLOSED = "CLOSED"


STAFF_ROLES: Final = frozenset({Role.DESK_STAFF, Role.SUPERVISOR})

TERMINAL_CLAIM_STATUSES: Final = frozenset(
    {
        ClaimStatus.SETTLED,
        ClaimStatus.PARTIALLY_SETTLED,
        ClaimStatus.REJECTED,
        ClaimStatus.PREAUTH_DENIED,
        ClaimStatus.CLOSED,
        ClaimStatus.CONVERTED_TO_REIMBURSEMENT,
    }
)
FINISHED_CLAIM_STATUSES: Final = frozenset({ClaimStatus.CLOSED, ClaimStatus.CONVERTED_TO_REIMBURSEMENT})

# Claim states from which each request type may be drafted, approved and sent.
SEND_STATES: Final[dict[RequestType, frozenset[ClaimStatus]]] = {
    RequestType.PREAUTH: frozenset({ClaimStatus.PREAUTH_DRAFT}),
    RequestType.ENHANCEMENT: frozenset({ClaimStatus.PREAUTH_APPROVED}),
    RequestType.DISCHARGE_AUTH: frozenset({ClaimStatus.PREAUTH_APPROVED, ClaimStatus.DISCHARGE_DENIED}),
    RequestType.CLAIM_SUBMISSION: frozenset({ClaimStatus.COLLECTING, ClaimStatus.FINAL_APPROVED}),
    RequestType.QUERY_REPLY: frozenset(
        {
            ClaimStatus.PREAUTH_QUERY,
            ClaimStatus.ENHANCEMENT_QUERY,
            ClaimStatus.DISCHARGE_QUERY,
            ClaimStatus.CLAIM_QUERY,
        }
    ),
}
# Claim status while the payer considers a request of the given effective type.
PENDING_STATUS: Final[dict[RequestType, ClaimStatus]] = {
    RequestType.PREAUTH: ClaimStatus.PREAUTH_SUBMITTED,
    RequestType.ENHANCEMENT: ClaimStatus.ENHANCEMENT_SUBMITTED,
    RequestType.DISCHARGE_AUTH: ClaimStatus.DISCHARGE_AUTH_SUBMITTED,
    RequestType.CLAIM_SUBMISSION: ClaimStatus.SUBMITTED,
}
QUERY_STATUS: Final[dict[RequestType, ClaimStatus]] = {
    RequestType.PREAUTH: ClaimStatus.PREAUTH_QUERY,
    RequestType.ENHANCEMENT: ClaimStatus.ENHANCEMENT_QUERY,
    RequestType.DISCHARGE_AUTH: ClaimStatus.DISCHARGE_QUERY,
    RequestType.CLAIM_SUBMISSION: ClaimStatus.CLAIM_QUERY,
}
DENIED_STATUS: Final[dict[RequestType, ClaimStatus]] = {
    RequestType.PREAUTH: ClaimStatus.PREAUTH_DENIED,
    RequestType.ENHANCEMENT: ClaimStatus.PREAUTH_APPROVED,  # Earlier authorization still stands.
    RequestType.DISCHARGE_AUTH: ClaimStatus.DISCHARGE_DENIED,
}

CASHLESS_REQUESTS: Final = frozenset(
    {
        RequestType.PREAUTH,
        RequestType.ENHANCEMENT,
        RequestType.DISCHARGE_AUTH,
    }
)
AUTHORIZATION_RESPONSES: Final = frozenset(
    {
        ResponseType.QUERY,
        ResponseType.APPROVED,
        ResponseType.PARTIALLY_APPROVED,
        ResponseType.DENIED,
    }
)
SETTLEMENT_RESPONSES: Final = frozenset(
    {
        ResponseType.QUERY,
        ResponseType.SETTLED,
        ResponseType.PARTIALLY_SETTLED,
        ResponseType.REJECTED,
    }
)
RESPONSES_NEEDING_REASON: Final = frozenset(
    {
        ResponseType.QUERY,
        ResponseType.DENIED,
        ResponseType.REJECTED,
        ResponseType.PARTIALLY_APPROVED,
        ResponseType.PARTIALLY_SETTLED,
    }
)
RESPONSES_WITH_AMOUNT: Final = frozenset(
    {
        ResponseType.APPROVED,
        ResponseType.PARTIALLY_APPROVED,
        ResponseType.SETTLED,
        ResponseType.PARTIALLY_SETTLED,
    }
)
ADVERSE_RESPONSES: Final = frozenset(
    {
        ResponseType.PARTIALLY_APPROVED,
        ResponseType.PARTIALLY_SETTLED,
        ResponseType.DENIED,
        ResponseType.REJECTED,
    }
)

AWAITING_PAYER: Final = frozenset({RequestStatus.SENT, RequestStatus.OUTCOME_UNKNOWN})
SUBMITTED_REQUEST_STATUSES: Final = AWAITING_PAYER | {RequestStatus.RESPONDED}
INACTIVE_REQUEST_STATUSES: Final = frozenset({RequestStatus.RESPONDED, RequestStatus.CANCELLED})

WINDOW_TIMINGS: Final = frozenset({ExpenseTiming.PRE_HOSP, ExpenseTiming.POST_HOSP})
CLAIMABLE_TIMINGS: Final = WINDOW_TIMINGS | {ExpenseTiming.INPATIENT}
REVIEW_TIMINGS: Final = frozenset({ExpenseTiming.OUTSIDE_WINDOW, ExpenseTiming.UNDETERMINED})
