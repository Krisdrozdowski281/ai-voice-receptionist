# Layer: backend policy.
# Implements: ARCHITECTURE.md clause 8.5 (safety triage lives in the backend;
# the voice layer never decides; safety triage fails safely — a failed or
# unknown assessment stops pricing and booking and uses the approved
# human-escalation path), clause 6.2 rule 1 (validate before treating input
# as truth), and amendment A6.
"""Pure fail-safe policy for validated ``SafetyStatus`` values.

Decides whether a validated safety status must stop routine flow and require
human escalation. This is a deterministic pure function: no speech
classification, no keyword or negation matching, no safety scripts, no I/O,
no model, no database, and no FastAPI dependency. The deterministic
keyword-matcher triage itself is a separately scoped backend task (clause
8.5); this helper only consumes its validated result.
"""

from __future__ import annotations

from app.schemas import SafetyStatus


def requires_safety_escalation(status: SafetyStatus) -> bool:
    """Return whether a validated ``SafetyStatus`` requires escalation.

    ``Safe`` statuses allow the routine flow to continue. ``SAFETY_CONCERN``
    and ``EMERGENCY`` require escalation (clause 8.5: when a safety flag
    fires, the booking flow stops). ``UNKNOWN`` fails safely: an ambiguous
    or failed assessment must stop normal flow and use the approved
    human-escalation path (A6) rather than guessing.
    """
    return status is not SafetyStatus.SAFE
