"""What to do after a grievance closure reply. Decided by rules, never by the AI.

The AI only reads the reply and labels it (``ClosureVerdict``). This module
turns that label, the case's stage and its deadlines into the next step, so
the advice is the same every time and can be tested exhaustively.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Final, Literal, get_args

from legal.deadlines import DeadlineSet
from legal.escalation import Action, InvalidTransitionError, Stage

Verdict = Literal[
    "resolved",
    "partially_resolved",
    "transferred",
    "generic_reply",
    "rejected_with_reason",
    "unclear",
]
VERDICTS: Final[tuple[Verdict, ...]] = get_args(Verdict)

#: Verdicts that mean the problem is still there.
NOT_RESOLVED: Final[frozenset[Verdict]] = frozenset(
    {"partially_resolved", "transferred", "generic_reply", "rejected_with_reason"}
)

#: Stages in which a closure reply can be checked.
CHECKABLE_STAGES: Final[frozenset[Stage]] = frozenset(
    {Stage.GRIEVANCE_FILED, Stage.CLOSURE_CHECKED, Stage.CPGRAMS_APPEAL_FILED}
)

VERDICT_EXPLANATION: Final[dict[Verdict, str]] = {
    "resolved": "The reply says the problem was fixed.",
    "partially_resolved": "The reply deals with only some of your points.",
    "transferred": "The grievance was forwarded elsewhere instead of being resolved.",
    "generic_reply": "The reply is a standard message that does not deal with your problem.",
    "rejected_with_reason": "The grievance was rejected with a reason. If you disagree, you can "
    "appeal.",
    "unclear": "The reply could not be read clearly.",
}


@dataclass(frozen=True)
class ClosureDecision:
    """The recommended next step after a closure reply."""

    verdict: Verdict
    primary: Action | None
    alternatives: tuple[Action, ...]
    rule: str
    last_day: date | None = None
    verified: bool = True


def decide_after_closure(
    verdict: Verdict, *, stage: Stage, deadlines: DeadlineSet, today: date
) -> ClosureDecision:
    """The next step for ``verdict`` at ``stage``, bounded by ``deadlines``.

    ``deadlines`` should already include the closure date (``closed_on``),
    so the appeal window, when it is known, can be applied.
    """
    if stage not in CHECKABLE_STAGES:
        msg = f"A closure reply cannot be checked when the case is {stage.value}."
        raise InvalidTransitionError(msg)

    if verdict == "unclear":
        return ClosureDecision(
            verdict,
            None,
            (),
            "Paste the text of the reply, or take a clearer photo, and check again.",
        )
    if verdict == "resolved":
        return ClosureDecision(
            verdict,
            Action.MARK_RESOLVED,
            (),
            "If the problem really is fixed, mark the case solved.",
        )

    if stage is Stage.CPGRAMS_APPEAL_FILED:
        return ClosureDecision(
            verdict,
            Action.FILE_RTI,
            (),
            "The appeal did not solve the problem. Ask under RTI for the file notings and the "
            "action taken on your grievance.",
        )

    appeal = deadlines.get("appeal_last_day")
    if appeal is not None and today > appeal.due:
        return ClosureDecision(
            verdict,
            Action.FILE_RTI,
            (),
            "The time to appeal has passed. Ask under RTI for the file notings and the action "
            "taken on your grievance.",
        )
    if appeal is None:
        return ClosureDecision(
            verdict,
            Action.FILE_CPGRAMS_APPEAL,
            (Action.FILE_RTI,),
            "Appeal to the Nodal Appellate Authority. The time limit for filing an appeal is not "
            "confirmed, so appeal as soon as you can. You can also ask under RTI for the action "
            "taken.",
            verified=False,
        )
    return ClosureDecision(
        verdict,
        Action.FILE_CPGRAMS_APPEAL,
        (Action.FILE_RTI,),
        "Appeal to the Nodal Appellate Authority before the last day. You can also ask under RTI "
        "for the action taken.",
        last_day=appeal.due,
        verified=appeal.verified,
    )
