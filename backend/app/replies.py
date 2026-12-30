"""Reply drafts. Fixed templates, so nothing is promised that the rules did not decide."""

from .models import Outcome, Policy, RuleResult, Status, Vehicle
from .rules import FIELD_LABELS

SIGN_OFF = "\n\nKind regards,\nAmendment Desk"


def draft_reply(
    status: Status,
    results: list[RuleResult],
    missing: list[str],
    policy: Policy | None,
    vehicle: Vehicle | None,
    start: str | None,
) -> str:
    if status in (Status.ACCEPTED, Status.APPROVED):
        text = (
            f"The change on policy {policy.policy_number} is done. From {start} the policy covers the "
            f"{vehicle.label} with plate {vehicle.plate}, in place of {policy.vehicle.plate}."
        )
    elif status is Status.DECLINED:
        text = "An underwriter has looked at your request and cannot accept this change. The policy stays as it is."
    elif status is Status.INFO_REQUESTED:
        needs = [f"- The {FIELD_LABELS[name]}" for name in missing]
        needs += [
            f"- {result.detail}. Could you check it?"
            for result in results
            if result.outcome is Outcome.ASK and result.code != "complete"
        ]
        text = "Thanks for your request. Before we can make this change we need:\n\n" + "\n".join(needs)
    else:
        text = "Thanks for your request. An underwriter is looking at it and will get back to you."
    return "Hello,\n\n" + text + SIGN_OFF
