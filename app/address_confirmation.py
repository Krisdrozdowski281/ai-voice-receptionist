"""Pure address state transitions for clauses 6.1.8, 7.1 and 8.2.

These are internal helpers, not additional voice tools. Caller decisions must
be supplied explicitly by the orchestrator; no speech interpretation, provider
lookup or persistence happens here. A correction invalidates the old UPRN.
"""

from typing import Annotated

from pydantic import ConfigDict, Field, model_validator

from app.postcode import validate_postcode
from app.schemas import (
    AddressCandidate, AddressConfirmationStatus, AddressMatchStatus, ContractModel,
)


class AddressState(ContractModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    postcode_normalised: str
    address_match_status: AddressMatchStatus
    address_confirmation_status: AddressConfirmationStatus
    address_text: Annotated[str, Field(min_length=1)]
    candidate_uprn: str | None = None

    @model_validator(mode="after")
    def validate_state(self) -> "AddressState":
        valid, normalised = validate_postcode(self.postcode_normalised)
        if not valid or normalised != self.postcode_normalised:
            raise ValueError("postcode must already be validated and normalised")
        if not self.address_text.strip():
            raise ValueError("address_text must not be blank")
        if self.candidate_uprn is not None:
            if not self.candidate_uprn.strip():
                raise ValueError("candidate_uprn must not be blank")
            if self.address_match_status is not AddressMatchStatus.MATCHED:
                raise ValueError("only a matched candidate may retain a UPRN")
            if self.address_confirmation_status in (
                AddressConfirmationStatus.CORRECTED, AddressConfirmationStatus.DECLINED,
            ):
                raise ValueError("corrected or declined candidates cannot retain a UPRN")
        if self.address_confirmation_status is AddressConfirmationStatus.CONFIRMED:
            if self.address_match_status is not AddressMatchStatus.MATCHED or self.candidate_uprn is None:
                raise ValueError("confirmation requires a matched candidate")
        return self

    @property
    def address_uprn(self) -> str | None:
        """Lead-ready UPRN, available only after explicit caller confirmation."""
        if self.address_confirmation_status is AddressConfirmationStatus.CONFIRMED:
            return self.candidate_uprn
        return None


def present_candidate(postcode: str, candidate: AddressCandidate) -> AddressState:
    """Present a backend-selected candidate; never automatically confirm it."""
    valid, normalised = validate_postcode(candidate.postcode)
    if not valid or normalised != postcode:
        raise ValueError("candidate does not belong to the validated postcode")
    return AddressState(
        postcode_normalised=postcode,
        address_match_status=AddressMatchStatus.MATCHED,
        address_confirmation_status=AddressConfirmationStatus.PENDING,
        address_text=", ".join(part for part in (
            candidate.line_1, candidate.line_2, candidate.post_town, postcode,
        ) if part),
        candidate_uprn=candidate.uprn,
    )


def confirm_candidate(state: AddressState) -> AddressState:
    """Record an explicit caller confirmation of the presented candidate."""
    if state.address_confirmation_status not in (
        AddressConfirmationStatus.PENDING, AddressConfirmationStatus.CONFIRMED,
    ) or state.address_match_status is not AddressMatchStatus.MATCHED:
        raise ValueError("a matched, presented candidate is required")
    return AddressState(**{
        **state.model_dump(),
        "address_confirmation_status": AddressConfirmationStatus.CONFIRMED,
    })


def correct_address(state: AddressState, raw_address: str) -> AddressState:
    """Preserve caller correction verbatim; a fresh lookup must establish a UPRN."""
    return AddressState(
        postcode_normalised=state.postcode_normalised,
        address_match_status=AddressMatchStatus.FALLBACK,
        address_confirmation_status=AddressConfirmationStatus.CORRECTED,
        address_text=raw_address,
    )


def decline_candidate(state: AddressState) -> AddressState:
    """Discard the rejected identity while retaining the read-back text."""
    return AddressState(
        postcode_normalised=state.postcode_normalised,
        address_match_status=state.address_match_status,
        address_confirmation_status=AddressConfirmationStatus.DECLINED,
        address_text=state.address_text,
    )
