"""Takes one email from inbox to decision."""

import hashlib
import logging
from datetime import UTC, date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import asyncpg

from . import repository as repo
from .extraction import PROMPT_VERSION, ExtractedEmail, ExtractionUnavailable, Extractor, trace
from .models import Email, Outcome, Policy, Reading, RuleResult, Status, Vehicle, compact
from .registry import Registry, RegistryUnavailable
from .replies import draft_reply
from .rules import NOT_APPROVABLE, RULESET_VERSION, Facts, decide, evaluate, missing_fields, parse_plate

logger = logging.getLogger(__name__)


class CannotDecide(Exception):
    pass


def today() -> date:
    return datetime.now(ZoneInfo("Europe/Amsterdam")).date()


async def process_email(
    pool: asyncpg.Pool,
    extractor: Extractor,
    registry: Registry,
    sandbox_id: UUID,
    ip_hash: str,
    limits: tuple[int, int, int],
    email: Email,
) -> UUID:
    received_on = today()
    content_hash = hashlib.sha256(
        "\0".join(
            (PROMPT_VERSION, extractor.model, received_on.isoformat(), email.subject, email.body)
        ).encode()
    ).hexdigest()
    cached = await repo.cached_extraction(pool, content_hash)
    await repo.reserve_usage(pool, sandbox_id, ip_hash, cached is None, limits)

    audit = [(email.sender, "Email received", email.subject or "(no subject)", datetime.now(UTC))]

    def log(actor: str, action: str, detail: str) -> None:
        audit.append((actor, action, detail, datetime.now(UTC)))

    reading = await _read(pool, extractor, email, received_on, content_hash, cached, log)

    policy = None
    if reading and (number := reading.policy_number.usable):
        policy = await repo.find_policy(pool, compact(number))
        log("Policy system", "Policy looked up", policy.policy_number if policy else f"{number} not found")

    vehicle, registry_available = None, True
    if reading and (plate := parse_plate(reading.new_plate.usable)):
        vehicle, registry_available = await _look_up(pool, registry, plate, log)

    results = evaluate(Facts(email.sender, received_on, reading, policy, vehicle, registry_available))
    status = decide(results)
    summary = _summarise(status, results)
    log(f"Mandate rules {RULESET_VERSION}", status.replace("_", " ").capitalize(), summary)

    start = reading.effective_date.usable if reading else None
    effective_date = date.fromisoformat(start) if start else None
    missing = missing_fields(reading) if reading else []
    return await repo.save_case(
        pool,
        sandbox_id=sandbox_id,
        email=email,
        status=status,
        summary=summary,
        reply=draft_reply(status, results, missing, policy, vehicle, _long_date(effective_date)),
        ruleset_version=RULESET_VERSION,
        policy=policy,
        vehicle=vehicle,
        effective_date=effective_date,
        reading=reading,
        results=results,
        audit=audit,
    )


async def _read(
    pool: asyncpg.Pool,
    extractor: Extractor,
    email: Email,
    received_on: date,
    content_hash: str,
    cached: ExtractedEmail | None,
    log,
) -> Reading | None:
    actor = f"Claude ({extractor.model})"
    try:
        extracted = cached or await extractor.extract(email, received_on)
    except ExtractionUnavailable:
        logger.warning("The reading service failed", exc_info=True)
        log(actor, "Could not read the email", "No answer from the reading service")
        return None
    if cached is None:
        await repo.cache_extraction(pool, content_hash, extracted)
    reading = trace(extracted, email)
    found = [field for field in reading.fields if field.value]
    traced = [field for field in found if field.traced]
    detail = f"{len(found)} values read, {len(traced)} traced back to the text"
    log(actor, "Email read", detail + (" (same email read earlier today)" if cached else ""))
    return reading


async def _look_up(pool: asyncpg.Pool, registry: Registry, plate: str, log) -> tuple[Vehicle | None, bool]:
    if vehicle := await repo.recent_vehicle(pool, plate):
        log("RDW register", "Vehicle looked up", f"{plate}: {vehicle.label} (checked in the last 24 hours)")
        return vehicle, True
    try:
        found = await registry.find(plate)
    except RegistryUnavailable:
        log("RDW register", "No answer", f"{plate} could not be checked")
        return None, False
    if found is None:
        log("RDW register", "Vehicle looked up", f"{plate} not found")
        return None, True
    log("RDW register", "Vehicle looked up", f"{plate}: {found.label}")
    return await repo.save_vehicle(pool, found), True


def _summarise(status: Status, results: list[RuleResult]) -> str:
    if status is Status.ACCEPTED:
        return f"All {len(results)} checks passed"
    wanted = Outcome.ASK if status is Status.INFO_REQUESTED else Outcome.REFER
    return ". ".join(result.detail for result in results if result.outcome is wanted)


def blocked_from_approval(case: dict) -> str | None:
    """Why an underwriter cannot approve this case, or None if they can."""
    if case["policy_id"] is None or case["new_vehicle_id"] is None or case["effective_date"] is None:
        return "The policy, vehicle or start date has not been confirmed, so this can only be declined."
    for rule in case["rules"]:
        if rule["code"] in NOT_APPROVABLE and rule["outcome"] == Outcome.REFER:
            return f"This can only be declined. {rule['detail']}."
    return None


async def underwrite(pool: asyncpg.Pool, case: dict, approve: bool, underwriter: str, note: str) -> None:
    if approve and (reason := blocked_from_approval(case)):
        raise CannotDecide(reason)
    status = Status.APPROVED if approve else Status.DECLINED
    policy: Policy | None = await repo.get_policy(pool, case["policy_id"]) if case["policy_id"] else None
    vehicle = await repo.get_vehicle(pool, case["new_vehicle_id"]) if case["new_vehicle_id"] else None
    saved = await repo.record_underwriting(
        pool,
        case["id"],
        status,
        underwriter,
        f"{status.capitalize()} by {underwriter}",
        draft_reply(status, [], [], policy, vehicle, _long_date(case["effective_date"])),
        note or "No note added",
    )
    if not saved:
        raise CannotDecide("This case has already been decided.")


def _long_date(value: date | None) -> str | None:
    return f"{value.day} {value:%B %Y}" if value else None
