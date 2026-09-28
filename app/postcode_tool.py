# Layer: backend orchestrator.
# Implements: ARCHITECTURE.md clause 6.2 rules 1 and 4 (validate before
# treating input as truth; machine-readable failures, never raise into the
# voice layer), clause 7 (`validate_postcode`: syntax/normalisation only, no
# external call), clause 8.2 (postcode gate before address lookup), and
# amendment A4.
"""Pure backend handler for the clause-7 ``validate_postcode`` tool.

Bridges the typed request/response contracts in ``app.schemas`` to the
existing deterministic gate in ``app.postcode``. This is a pure function:
no FastAPI route, no database, no address lookup, no external service. A
pass here is syntax only — it never implies the property has been confirmed
(A4). Invalid input returns the machine-readable failure envelope rather
than raising (clause 6.2 rule 4).
"""

from __future__ import annotations

from app.postcode import validate_postcode
from app.schemas import (
    FailureReason,
    ToolFailure,
    ValidatePostcodeRequest,
    ValidatePostcodeResult,
)


def handle_validate_postcode(
    request: ValidatePostcodeRequest,
) -> ValidatePostcodeResult | ToolFailure:
    """Validate and normalise the raw caller postcode.

    Returns ``ValidatePostcodeResult`` (serialising to exactly
    ``{"ok": True, "postcode_normalised": ...}``) on success, or
    ``ToolFailure(reason=FailureReason.INVALID_INPUT)`` (serialising to
    ``{"ok": False, "reason": "invalid_input"}``) for any input the
    deterministic gate rejects. No external call is made.
    """
    ok, postcode_normalised = validate_postcode(request.postcode_raw)
    if not ok or postcode_normalised is None:
        return ToolFailure(reason=FailureReason.INVALID_INPUT)
    return ValidatePostcodeResult(postcode_normalised=postcode_normalised)
