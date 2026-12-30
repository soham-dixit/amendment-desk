"""The mandate, as plain code. Nothing in this file calls a model or a database."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

from .models import Outcome, Policy, Reading, RuleResult, Status, Vehicle, compact

RULESET_VERSION = "2026-12"
MAX_INCREASE = 0.25
MAX_DAYS_AHEAD = 90

FIELD_LABELS = {
    "policy_number": "policy number",
    "new_plate": "licence plate of the new vehicle",
    "effective_date": "date the change should start",
}

# An underwriter can widen the mandate, but cannot amend a policy that is not running.
NOT_APPROVABLE = {"request_type", "policy_in_force"}


@dataclass(frozen=True)
class Facts:
    """Everything known about a case at the moment of decision."""

    sender: str
    today: date
    reading: Reading | None  # None: the email could not be read
    policy: Policy | None
    new_vehicle: Vehicle | None
    registry_available: bool = True


def parse_plate(value: str | None) -> str | None:
    plate = compact(value or "")
    return plate if re.fullmatch(r"[A-Z0-9]{6}", plate) else None


def missing_fields(reading: Reading) -> list[str]:
    required = (reading.policy_number, reading.new_plate, reading.effective_date)
    return [field.name for field in required if not field.usable]


def evaluate(facts: Facts) -> list[RuleResult]:
    checks = (
        ("readable", "Email read", _readable),
        ("request_type", "Request is a plate change", _request_type),
        ("complete", "Request is complete", _complete),
        ("policy_found", "Policy exists", _policy_found),
        ("sender", "Sender is the broker of record", _sender),
        ("current_plate", "Current plate matches the policy", _current_plate),
        ("policy_in_force", "Policy is in force", _policy_in_force),
        ("effective_date", "Start date is within the mandate", _effective_date),
        ("vehicle_found", "New vehicle is in the RDW register", _vehicle_found),
        ("category", "Same type of vehicle", _category),
        ("weight", "Weight is within the mandate", _weight),
        ("value", "List price is within the mandate", _value),
        ("export", "Vehicle is not marked for export", _export),
    )
    return [RuleResult(code, title, *check(facts)) for code, title, check in checks]


def decide(results: list[RuleResult]) -> Status:
    outcomes = {result.code: result.outcome for result in results}
    # Never ask an unknown sender for policy details, and never blame the broker for our own outage.
    for code in ("readable", "request_type", "sender"):
        if outcomes[code] is Outcome.REFER:
            return Status.REFERRED
    if Outcome.ASK in outcomes.values():
        return Status.INFO_REQUESTED
    # Fail closed: only a full set of passes is accepted.
    if all(outcome is Outcome.PASS for outcome in outcomes.values()):
        return Status.ACCEPTED
    return Status.REFERRED


Verdict = tuple[Outcome, str]
NOT_RUN: Verdict = (Outcome.NOT_RUN, "Needs an earlier check to pass first")


def _readable(facts: Facts) -> Verdict:
    if facts.reading is None:
        return Outcome.REFER, "The reading service did not answer, so a person has to read this email"
    return Outcome.PASS, "Every value used below was found word for word in the email"


def _request_type(facts: Facts) -> Verdict:
    if facts.reading is None:
        return NOT_RUN
    if not facts.reading.is_plate_change:
        return Outcome.REFER, "This does not look like a plate change"
    return Outcome.PASS, "The broker asks to replace the insured vehicle"


def _complete(facts: Facts) -> Verdict:
    if facts.reading is None:
        return NOT_RUN
    if missing := missing_fields(facts.reading):
        return Outcome.ASK, "Missing: " + ", ".join(FIELD_LABELS[name] for name in missing)
    return Outcome.PASS, "Policy number, new plate and start date are all present"


def _policy_found(facts: Facts) -> Verdict:
    number = facts.reading and facts.reading.policy_number.usable
    if not number:
        return NOT_RUN
    if facts.policy is None:
        return Outcome.ASK, f"No policy with number {number}"
    return Outcome.PASS, f"{facts.policy.policy_number}, {facts.policy.holder_name}"


def _sender(facts: Facts) -> Verdict:
    if facts.policy is None:
        return NOT_RUN
    if facts.sender.lower() != facts.policy.broker_email:
        return Outcome.REFER, f"{facts.sender} is not the broker on this policy"
    return Outcome.PASS, f"{facts.policy.broker_name} manages this policy"


def _current_plate(facts: Facts) -> Verdict:
    if facts.policy is None:
        return NOT_RUN
    insured = facts.policy.vehicle.plate
    stated = facts.reading and facts.reading.current_plate.usable
    if not stated:
        return Outcome.PASS, f"Not mentioned in the email. The policy covers {insured}"
    if compact(stated) != insured:
        return Outcome.REFER, f"The email says {compact(stated)}, the policy covers {insured}"
    return Outcome.PASS, f"{insured} is the insured vehicle"


def _policy_in_force(facts: Facts) -> Verdict:
    start = _start_date(facts)
    if facts.policy is None or start is None:
        return NOT_RUN
    period = f"{_day(facts.policy.starts_on)} to {_day(facts.policy.ends_on)}"
    if not facts.policy.starts_on <= start < facts.policy.ends_on:
        return Outcome.REFER, f"The policy runs from {period}"
    return Outcome.PASS, f"Runs from {period}"


def _effective_date(facts: Facts) -> Verdict:
    start = _start_date(facts)
    if start is None:
        return NOT_RUN
    if start < facts.today:
        return Outcome.REFER, f"{_day(start)} is in the past. Backdating needs an underwriter"
    if start > facts.today + timedelta(days=MAX_DAYS_AHEAD):
        return Outcome.REFER, f"{_day(start)} is more than {MAX_DAYS_AHEAD} days ahead"
    return Outcome.PASS, f"{_day(start)} is within {MAX_DAYS_AHEAD} days"


def _vehicle_found(facts: Facts) -> Verdict:
    stated = facts.reading and facts.reading.new_plate.usable
    if not stated:
        return NOT_RUN
    if parse_plate(stated) is None:
        return Outcome.ASK, f"{stated} is not a valid Dutch plate"
    if not facts.registry_available:
        return Outcome.REFER, "The RDW register did not answer, so the vehicle could not be confirmed"
    if facts.new_vehicle is None:
        return Outcome.ASK, f"RDW has no vehicle with plate {parse_plate(stated)}"
    return Outcome.PASS, f"{facts.new_vehicle.plate} is a {facts.new_vehicle.label}"


def _category(facts: Facts) -> Verdict:
    if facts.policy is None or facts.new_vehicle is None:
        return NOT_RUN
    old, new = facts.policy.vehicle.category, facts.new_vehicle.category
    if old != new:
        return Outcome.REFER, f"Changes from {old} to {new}"
    return Outcome.PASS, f"Both are registered as {new}"


def _weight(facts: Facts) -> Verdict:
    return _increase(facts, "mass_kg", lambda number: f"{number:,} kg")


def _value(facts: Facts) -> Verdict:
    return _increase(facts, "list_price_eur", lambda number: f"€{number:,}")


def _increase(facts: Facts, attribute: str, show) -> Verdict:
    if facts.policy is None or facts.new_vehicle is None:
        return NOT_RUN
    old, new = getattr(facts.policy.vehicle, attribute), getattr(facts.new_vehicle, attribute)
    if old is None or new is None:
        return Outcome.REFER, "RDW does not list this figure, so it cannot be compared"
    change = (new - old) / old
    detail = f"{show(old)} to {show(new)} ({change:+.0%}). The mandate allows up to +{MAX_INCREASE:.0%}"
    return (Outcome.REFER if change > MAX_INCREASE else Outcome.PASS), detail


def _export(facts: Facts) -> Verdict:
    if facts.new_vehicle is None:
        return NOT_RUN
    if facts.new_vehicle.export_flag:
        return Outcome.REFER, "RDW lists this vehicle as exported"
    return Outcome.PASS, "No export mark in the register"


def _start_date(facts: Facts) -> date | None:
    value = facts.reading and facts.reading.effective_date.usable
    return date.fromisoformat(value) if value else None


def _day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"
