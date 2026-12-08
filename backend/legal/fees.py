"""RTI application-fee statements for drafts.

The Central fee is Rs 10 (RTI Rules, 2012), and BPL applicants pay nothing
(Section 7(5)). State fees vary and are not verified, so for state
authorities the statement names no amount and the result is marked
unverified, which makes the UI say "check the fee with the authority".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from legal import rules
from legal.data import StatePortal


@dataclass(frozen=True)
class FeeInfo:
    """What to write about the fee, and how sure we are."""

    statement: str
    amount_rupees: int | None
    verified: bool


def fee_info(
    level: Literal["central", "state", "unknown"],
    *,
    is_bpl: bool,
    state: StatePortal | None = None,
) -> FeeInfo:
    """Return the fee statement for an RTI application."""
    if is_bpl:
        return FeeInfo(
            statement=(
                "I belong to a Below Poverty Line (BPL) family, so no fee is payable under "
                f"{rules.RTI_BPL_FEE_SECTION} of the Act. A copy of my BPL card is attached."
            ),
            amount_rupees=rules.RTI_BPL_FEE_RUPEES,
            verified=True,
        )
    if level == "central":
        return FeeInfo(
            statement=(
                f"The application fee of Rs {rules.RTI_CENTRAL_FEE_RUPEES} under the "
                f"{rules.RTI_FEE_RULES} is paid."
            ),
            amount_rupees=rules.RTI_CENTRAL_FEE_RUPEES,
            verified=True,
        )
    if state is not None and state.verified and state.rti_fee_rupees is not None:
        return FeeInfo(
            statement=f"The application fee of Rs {state.rti_fee_rupees} prescribed by "
            f"{state.name} is paid.",
            amount_rupees=state.rti_fee_rupees,
            verified=True,
        )
    where = f"by {state.name}" if state is not None else "for this public authority"
    return FeeInfo(
        statement=f"The application fee prescribed {where} is paid.",
        amount_rupees=None,
        verified=False,
    )
