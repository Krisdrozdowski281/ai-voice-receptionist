# Layer: backend orchestrator.
# Implements: ARCHITECTURE.md clause 6.2 rule 1 (postcode syntax and
# normalisation is the first gate; external lookup is a separate operation),
# clause 7 (`validate_postcode`: syntax/normalisation only, no external call),
# and amendment A4.
"""Deterministic UK postcode syntax gate.

`validate_postcode` accepts raw caller/voice-layer text, normalises it, and
performs a syntax check only. A syntactically valid postcode is **not** a
confirmed property (A4): address confirmation is a separate, later operation.
No network calls are made here.
"""

from __future__ import annotations

import re

# Collapsed (no-space) outward + inward code.
# Outward: 1-2 letters, a digit, optional letter/digit (AA9 / A9 / A99 /
# AA99 / A9A), then inward: digit + 2 letters.
_COLLAPSED_RE = re.compile(r"^[A-Z]{1,2}[0-9][A-Z0-9]?[0-9][A-Z]{2}$")

# The single irregular UK postcode (Great Yarmouth).
_GIR_COLLAPSED = "GIR0AA"
_GIR_NORMALISED = "GIR 0AA"


def normalise_postcode(raw: str) -> str | None:
    """Uppercase and re-space a raw postcode string.

    Returns None when the input is empty, not a string, or contains any
    character a UK postcode cannot contain (letters and digits only after
    stripping). This is formatting only — it does not prove validity.
    """
    if not isinstance(raw, str):
        return None
    if re.search(r"[^A-Za-z0-9 ]", raw):
        return None
    collapsed = re.sub(r"\s+", "", raw).upper()
    if not (5 <= len(collapsed) <= 8):
        return None
    if collapsed == _GIR_COLLAPSED:
        return _GIR_NORMALISED
    return f"{collapsed[:-3]} {collapsed[-3:]}"


def validate_postcode(postcode_raw: str) -> tuple[bool, str | None]:
    """Syntax/normalisation gate for `validate_postcode`.

    Returns `(ok, postcode_normalised)`. `ok` is True only when the raw input
    normalises to a syntactically valid UK postcode. No external call and no
    geographic lookup (clause 7, A4) — a valid result never implies the
    property has been confirmed.
    """
    normalised = normalise_postcode(postcode_raw)
    if normalised is None:
        return False, None
    collapsed = normalised.replace(" ", "")
    if collapsed == _GIR_COLLAPSED:
        return True, normalised
    if _COLLAPSED_RE.fullmatch(collapsed) is None:
        return False, None
    return True, normalised
