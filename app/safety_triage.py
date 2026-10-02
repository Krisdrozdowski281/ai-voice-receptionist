"""Deterministic safety triage and fixed-script lookup.

This module implements the backend-first safety boundary from
``ARCHITECTURE.md`` clause 8.5.  It intentionally has no model, network,
database, framework, or provider dependency.  A later model-based ambiguity
path must not override a deterministic match made here.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from app.schemas import SafetyStatus


class SafetyScriptNotFoundError(KeyError):
    """Raised when a caller requests an unknown fixed safety script."""


@dataclass(frozen=True)
class SafetyAssessment:
    """The validated result of one deterministic safety assessment."""

    raw_text: str
    status: SafetyStatus
    safety_script_id: str | None
    priority: bool = False


_NEGATION_RE = re.compile(
    r"\b(?:no|not|never|without|don't|doesn't|didn't|isn't|wasn't|weren't)\b"
)
_INTERNAL_NEGATION_RE = re.compile(
    r"\b(?:not|never|don't|doesn't|didn't|isn't|wasn't|weren't)\b"
)


def _normalise(text: str) -> str:
    return " ".join(text.casefold().split())


def _is_negated(text: str, start: int, end: int) -> bool:
    """Return whether a trigger is locally negated before or inside its match."""

    preceding = text[max(0, start - 48) : start]
    # Negation belongs to its clause, not to a later correction or conjunction.
    preceding = re.split(r"[.!?,;]|\b(?:but|actually|however|now)\b", preceding)[-1]
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", preceding)
    if any(_NEGATION_RE.fullmatch(word) for word in words[-4:]):
        return True
    # A multiword trigger can contain its negation after the subject, as in
    # "child ... not locked inside".
    return _INTERNAL_NEGATION_RE.search(text[start:end]) is not None


def _contains_active(text: str, patterns: tuple[str, ...]) -> bool:
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            if not _is_negated(text, match.start(), match.end()):
                return True
    return False


# Ordered from immediate emergency triggers to lower-severity priority.  The
# first active match wins, so an emergency always outranks a priority concern.
_EMERGENCY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "gas_emergency",
        (
            r"\b(?:smell(?:ing|s)?\s+(?:of\s+)?gas|gas\s+(?:smell|leak|leaking)|leak(?:ing)?\s+gas)\b",
        ),
    ),
    (
        "carbon_monoxide",
        (
            r"\b(?:carbon\s+monoxide|co)\s+(?:alarm|detector)\b",
            r"\b(?:alarm|detector)\s+(?:is\s+)?(?:sounding|going\s+off)\b.*\b(?:carbon\s+monoxide|co)\b",
        ),
    ),
    (
        "electrical_hazard",
        (
            r"\b(?:burning|burnt|burned)\s+smell\b",
            r"\b(?:sparks?|sparking)\b",
            r"\bsmoke\s+(?:from|coming\s+from)\s+(?:the\s+)?sockets?\b",
            r"\b(?:sockets?|electrics?)\s+(?:are\s+)?(?:smoking|sparking)\b",
        ),
    ),
    (
        "water_electrical",
        (
            r"\bwater\s+(?:near|by|around)\s+(?:the\s+)?(?:electrics?|socket|switch)\b",
            r"\bwater\s+(?:is\s+)?(?:(?:coming|dripping|pouring|leaking)\s+)?through\s+(?:(?:the|my|kitchen|bathroom)\s+)*(?:light|light\s+fitting|ceiling\s+light)\b",
            r"\bwater\s+(?:near|by|around)\s+(?:a\s+)?(?:light|light\s+fitting)\b",
        ),
    ),
    (
        "flooding",
        (
            r"\b(?:uncontrollable|can'?t\s+stop|cannot\s+stop)\s+(?:water|leak|leaking)\b",
            r"\b(?:flooding|flooded|major\s+flood)\b",
        ),
    ),
    (
        "lockout_vulnerability",
        (
            r"\b(?:child|children|baby|infant|disabled|vulnerable\s+adult|medical\s+need|medical\s+equipment)\b.*?\b(?:locked\s+out|locked\s+inside|inside)\b",
            r"\b(?:locked\s+out|locked\s+inside)\b.*?\b(?:child|children|baby|infant|disabled|vulnerable\s+adult|medical\s+need|medical\s+equipment)\b",
        ),
    ),
)

_PRIORITY_RULES: tuple[str, ...] = (
    r"\b(?:no|without)\s+(?:heating|heat)\b.*\b(?:elderly|infant|baby|disabled|medical|vulnerable)\b",
    r"\b(?:elderly|infant|baby|disabled|medical|vulnerable)\b.*\b(?:no|without)\s+(?:heating|heat)\b",
)

_FIXED_SCRIPTS: dict[str, str] = {
    "gas_emergency": (
        "National Gas Emergency: 0800 111 999. "
        "Do not operate electrical switches."
    ),
    "carbon_monoxide": "National Gas Emergency: 0800 111 999. Evacuate.",
    "electrical_hazard": (
        "Do not touch. Isolate at consumer unit if safe."
    ),
    "water_electrical": (
        "Do not touch. Isolate at consumer unit if safe."
    ),
    "flooding": "Locate stopcock if known.",
    "lockout_vulnerability": (
        "If a child, vulnerable adult, or someone needing medical help is locked inside "
        "and may be in immediate danger, call 999 now. Please do not wait for a "
        "locksmith or for this service."
    ),
}


def get_safety_script(safety_script_id: str) -> str:
    """Return a fixed script verbatim for a known script identifier."""

    try:
        return _FIXED_SCRIPTS[safety_script_id]
    except KeyError as exc:
        raise SafetyScriptNotFoundError(safety_script_id) from exc


def assess_safety(raw_text: str) -> SafetyAssessment:
    """Assess one caller utterance using deterministic clause 8.5 rules."""

    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("raw_text must be a non-blank string")

    text = _normalise(raw_text)
    for script_id, patterns in _EMERGENCY_RULES:
        if _contains_active(text, patterns):
            return SafetyAssessment(
                raw_text=raw_text,
                status=SafetyStatus.EMERGENCY,
                safety_script_id=script_id if script_id in _FIXED_SCRIPTS else None,
            )

    if _contains_active(text, _PRIORITY_RULES):
        return SafetyAssessment(
            raw_text=raw_text,
            status=SafetyStatus.SAFE,
            safety_script_id=None,
            priority=True,
        )

    return SafetyAssessment(
        raw_text=raw_text,
        status=SafetyStatus.SAFE,
        safety_script_id=None,
    )
