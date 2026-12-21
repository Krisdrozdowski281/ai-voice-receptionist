# Layer: backend orchestrator.
# Implements: ARCHITECTURE.md clause 7 (interface rules), 7.1 (payload schemas
# and time budgets), 8.8 (timeout = unknown outcome), HANDOVER.md section 7.
# Stage 2: budgets are recorded here and tested before any implementation.
"""Backend configuration: timeout budgets, TTLs, and configured value sets.

Per clause 7.1 each tool records a server-side budget *before* implementation.
Budgets must cover normal work without assuming that database, model, address,
calendar, or SMS operations all complete within two seconds.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Voice model
# --------------------------------------------------------------------------

# Single source for the voice model used by the phone and browser paths.
# Verified 2026-12-21: https://developers.openai.com/api/docs/models/gpt-live-1.2
# Replaces gpt-live-1, which shuts down on 2027-06-01:
# https://developers.openai.com/api/docs/deprecations
GPT_LIVE_MODEL: str = "gpt-live-1.2"

# --------------------------------------------------------------------------
# Per-tool timeout budgets (clause 7 / 7.1 / 8.8)
# --------------------------------------------------------------------------

# Owner SMS must be delivered within 30 seconds of call end (clauses 6.2, 8.5).
OWNER_SMS_TARGET_SECONDS: float = 30.0

# Redis hold default TTL (clause 6.3: active holds expire without intervention).
HOLD_TTL_DEFAULT_SECONDS: float = 120.0

# Idempotency keys are retained long enough to reconcile late results
# (clause 7.1). External action retries reconcile against the key first.
IDEMPOTENCY_RETENTION_SECONDS: float = 24 * 3600.0


@dataclass(frozen=True)
class ToolBudget:
    """Documented timeout budget for one clause-7 tool."""

    tool: str
    budget_seconds: float
    rationale: str


TOOL_TIMEOUT_BUDGETS: dict[str, ToolBudget] = {
    "capture_problem": ToolBudget(
        "capture_problem", 4.0,
        "Includes deterministic safety matcher plus delegated model "
        "classification (HANDOVER.md section 3). Model call is not assumed "
        "to finish within 2s.",
    ),
    "reassess_safety": ToolBudget(
        "reassess_safety", 4.0,
        "Keyword matcher first; model only for ambiguous cases (clause 7).",
    ),
    "get_safety_script": ToolBudget(
        "get_safety_script", 1.0,
        "Fixed in-memory scripts; no I/O (clause 7).",
    ),
    "validate_postcode": ToolBudget(
        "validate_postcode", 1.0,
        "Pure syntax/normalisation, no external call (clause 7, A4).",
    ),
    "lookup_addresses": ToolBudget(
        "lookup_addresses", 5.0,
        "External address lookup (Ideal Postcodes) with retry headroom.",
    ),
    "cleanse_address": ToolBudget(
        "cleanse_address", 6.0,
        "External fallback cleanse (clause 8.8).",
    ),
    "get_pricing": ToolBudget(
        "get_pricing", 2.0,
        "PostgreSQL read of configured ranges (clause 8.4). Not used in the "
        "first pilot (A1).",
    ),
    "check_availability": ToolBudget(
        "check_availability", 3.0,
        "Read-only calendar query, no commitment (clause 7).",
    ),
    "hold_slot": ToolBudget(
        "hold_slot", 2.0,
        "Redis TTL write (clause 6.3).",
    ),
    "confirm_booking": ToolBudget(
        "confirm_booking", 5.0,
        "PostgreSQL transaction with atomic active-booking exclusion plus "
        "final authoritative calendar check (A3).",
    ),
    "release_hold": ToolBudget(
        "release_hold", 2.0,
        "Redis delete (clause 7).",
    ),
    "create_lead": ToolBudget(
        "create_lead", 4.0,
        "PostgreSQL write; must commit before the call is treated as safely "
        "captured (clauses 6.2, 8.8).",
    ),
    "send_owner_sms": ToolBudget(
        "send_owner_sms", 5.0,
        "Durable outbox enqueue plus first delivery attempt; delivery target "
        "is within 30s of call end (clauses 6.2, 7, 8.8).",
    ),
    "escalate_to_human": ToolBudget(
        "escalate_to_human", 3.0,
        "Backend decides transfer vs callback (clause 8.7).",
    ),
}


# --------------------------------------------------------------------------
# Configured value sets (clause 7.1)
# --------------------------------------------------------------------------

# First pilot trades (HANDOVER.md section 3 go-to-market: plumbers, locksmiths).
CONFIGURED_TRADE_CATEGORIES: frozenset[str] = frozenset(
    {"plumbing", "locksmith"}
)

# Configured subcategories per category. Anything else must be "unknown".
# These are business configuration (clauses 6.2, 7.1), not model output.
CONFIGURED_SUBCATEGORIES: dict[str, frozenset[str]] = {
    "plumbing": frozenset(
        {
            "leak",
            "blocked_drain",
            "boiler",
            "water_heater",
            "toilet",
            "tap",
            "flooding",
        }
    ),
    "locksmith": frozenset(
        {
            "lockout",
            "broken_key",
            "lock_damage",
            "door_secure",
        }
    ),
    "other": frozenset(set()),
}


@dataclass(frozen=True)
class BudgetReport:
    """Convenience accessor used by tests to assert clause-7 coverage."""

    budgets: dict[str, ToolBudget] = field(
        default_factory=lambda: TOOL_TIMEOUT_BUDGETS
    )

    @property
    def tool_names(self) -> list[str]:
        return sorted(self.budgets)
