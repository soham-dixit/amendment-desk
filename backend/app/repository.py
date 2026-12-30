"""All SQL lives here."""

from datetime import date, datetime
from uuid import UUID

import asyncpg

from .extraction import ExtractedEmail
from .models import Email, Policy, Reading, RuleResult, Status, Vehicle, compact

VEHICLE_COLUMNS = "id, plate, category, make, model, colour, first_registered, mass_kg, list_price_eur, export_flag, fetched_at"


class LimitReached(Exception):
    pass


async def ensure_sandbox(pool: asyncpg.Pool, sandbox_id: UUID | None) -> UUID:
    if sandbox_id and await pool.fetchval("select 1 from desk.sandboxes where id = $1", sandbox_id):
        return sandbox_id
    return await pool.fetchval("insert into desk.sandboxes default values returning id")


async def reserve_usage(
    pool: asyncpg.Pool, sandbox_id: UUID, ip_hash: str, used_model: bool, limits: tuple[int, int, int]
) -> None:
    async with pool.acquire() as connection, connection.transaction():
        # Serialised, so parallel requests cannot slip past a limit together.
        await connection.execute("select pg_advisory_xact_lock(724101)")
        used = await connection.fetchrow(
            """
            select count(*) filter (where sandbox_id = $1 and created_at > now() - interval '1 hour') as sandbox,
                   count(*) filter (where ip_hash = $2 and created_at > now() - interval '1 hour') as ip,
                   count(*) filter (where used_model) as model
            from desk.usage_events
            where created_at > now() - interval '1 day'
            """,
            sandbox_id,
            ip_hash,
        )
        per_sandbox, per_ip, per_day = limits
        if used["sandbox"] >= per_sandbox or used["ip"] >= per_ip:
            raise LimitReached("You have sent a lot of emails in the last hour. Please try again later.")
        if used_model and used["model"] >= per_day:
            raise LimitReached(
                "The demo has reached its daily limit for new emails. The samples may still work."
            )
        await connection.execute(
            "insert into desk.usage_events (sandbox_id, ip_hash, used_model) values ($1, $2, $3)",
            sandbox_id,
            ip_hash,
            used_model,
        )


async def cached_extraction(pool: asyncpg.Pool, content_hash: str) -> ExtractedEmail | None:
    result = await pool.fetchval(
        "select result from desk.extraction_cache where content_hash = $1", content_hash
    )
    return ExtractedEmail.model_validate_json(result) if result else None


async def cache_extraction(pool: asyncpg.Pool, content_hash: str, extracted: ExtractedEmail) -> None:
    await pool.execute(
        "insert into desk.extraction_cache (content_hash, result) values ($1, $2) on conflict do nothing",
        content_hash,
        extracted.model_dump_json(),
    )


async def find_policy(pool: asyncpg.Pool, compact_number: str) -> Policy | None:
    row = await pool.fetchrow(
        "select * from desk.policies where regexp_replace(upper(policy_number), '[^A-Z0-9]', '', 'g') = $1",
        compact_number,
    )
    if row is None:
        return None
    vehicle = await get_vehicle(pool, row["vehicle_id"])
    return Policy(**{key: value for key, value in row.items() if key != "vehicle_id"}, vehicle=vehicle)


async def list_policies(pool: asyncpg.Pool) -> list[dict]:
    rows = await pool.fetch(
        """
        select p.policy_number, p.holder_name, p.broker_name, p.broker_email, p.ends_on, v.plate, v.make, v.model
        from desk.policies p join desk.vehicles v on v.id = p.vehicle_id
        order by p.id
        """
    )
    return [dict(row) for row in rows]


async def get_vehicle(pool: asyncpg.Pool, vehicle_id: int) -> Vehicle:
    row = await pool.fetchrow(f"select {VEHICLE_COLUMNS} from desk.vehicles where id = $1", vehicle_id)
    return Vehicle(**row)


async def recent_vehicle(pool: asyncpg.Pool, plate: str) -> Vehicle | None:
    row = await pool.fetchrow(
        f"""
        select {VEHICLE_COLUMNS} from desk.vehicles
        where plate = $1 and fetched_at > now() - interval '24 hours'
        order by fetched_at desc limit 1
        """,
        plate,
    )
    return Vehicle(**row) if row else None


async def save_vehicle(pool: asyncpg.Pool, vehicle: Vehicle) -> Vehicle:
    row = await pool.fetchrow(
        f"""
        insert into desk.vehicles
            (plate, category, make, model, colour, first_registered, mass_kg, list_price_eur, export_flag)
        values ($1, $2, $3, $4, $5, $6, $7, $8, $9)
        returning {VEHICLE_COLUMNS}
        """,
        vehicle.plate,
        vehicle.category,
        vehicle.make,
        vehicle.model,
        vehicle.colour,
        vehicle.first_registered,
        vehicle.mass_kg,
        vehicle.list_price_eur,
        vehicle.export_flag,
    )
    return Vehicle(**row)


async def save_case(
    pool: asyncpg.Pool,
    *,
    sandbox_id: UUID,
    email: Email,
    status: Status,
    summary: str,
    reply: str,
    ruleset_version: str,
    policy: Policy | None,
    vehicle: Vehicle | None,
    effective_date: date | None,
    reading: Reading | None,
    results: list[RuleResult],
    audit: list[tuple[str, str, str, datetime]],
) -> UUID:
    """Write the case, its evidence and its audit trail together, or not at all."""
    received_at, finished_at = audit[0][3], audit[-1][3]
    async with pool.acquire() as connection, connection.transaction():
        case_id = await connection.fetchval(
            """
            insert into desk.amendments
                (sandbox_id, sender, subject, body, status, summary, reply_draft, ruleset_version,
                 policy_id, new_vehicle_id, effective_date, received_at, decided_at)
            values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
            returning id
            """,
            sandbox_id,
            email.sender,
            email.subject,
            email.body,
            status,
            summary,
            reply,
            ruleset_version,
            policy.id if policy else None,
            vehicle.id if vehicle else None,
            effective_date,
            received_at,
            finished_at if status is Status.ACCEPTED else None,
        )
        await connection.executemany(
            "insert into desk.extracted_fields values ($1, $2, $3, $4, $5, $6, $7, $8)",
            [
                (case_id, f.name, f.value, f.quote, f.source, f.start, f.end, f.traced)
                for f in (reading.fields if reading else [])
            ],
        )
        await connection.executemany(
            "insert into desk.rule_results values ($1, $2, $3, $4, $5, $6)",
            [(case_id, i, r.code, r.title, r.outcome, r.detail) for i, r in enumerate(results)],
        )
        await _add_audit(connection, case_id, audit)
    return case_id


async def record_underwriting(
    pool: asyncpg.Pool, case_id: UUID, status: Status, underwriter: str, summary: str, reply: str, reason: str
) -> bool:
    """Close a referred case. Returns False if someone else closed it first."""
    async with pool.acquire() as connection, connection.transaction():
        decided_at = await connection.fetchval(
            """
            update desk.amendments
            set status = $2, underwriter = $3, summary = $4, reply_draft = $5, decided_at = now()
            where id = $1 and status = 'referred'
            returning decided_at
            """,
            case_id,
            status,
            underwriter,
            summary,
            reply,
        )
        if decided_at is None:
            return False
        await _add_audit(
            connection, case_id, [(f"{underwriter}, underwriter", status.capitalize(), reason, decided_at)]
        )
    return True


async def _add_audit(connection, case_id: UUID, events: list[tuple[str, str, str, datetime]]) -> None:
    await connection.executemany(
        "insert into desk.audit_events (amendment_id, actor, action, detail, occurred_at) values ($1, $2, $3, $4, $5)",
        [(case_id, *event) for event in events],
    )


async def list_cases(pool: asyncpg.Pool, sandbox_id: UUID) -> list[dict]:
    rows = await pool.fetch(
        """
        select a.id, a.number, a.subject, a.sender, a.status, a.summary, a.received_at, p.holder_name
        from desk.amendments a left join desk.policies p on p.id = a.policy_id
        where a.sandbox_id = $1 order by a.received_at desc limit 50
        """,
        sandbox_id,
    )
    return [dict(row) for row in rows]


async def get_case(pool: asyncpg.Pool, sandbox_id: UUID, case_id: UUID) -> dict | None:
    row = await pool.fetchrow(
        "select * from desk.amendments where id = $1 and sandbox_id = $2", case_id, sandbox_id
    )
    if row is None:
        return None
    case = dict(row)
    case["fields"] = await _rows(
        pool,
        "select name, value, quote, source, start_pos, end_pos, traced from desk.extracted_fields "
        "where amendment_id = $1",
        case_id,
    )
    case["rules"] = await _rows(
        pool,
        "select code, title, outcome, detail from desk.rule_results where amendment_id = $1 order by position",
        case_id,
    )
    case["audit"] = await _rows(
        pool,
        "select actor, action, detail, occurred_at from desk.audit_events where amendment_id = $1 order by id",
        case_id,
    )
    return case


async def get_policy(pool: asyncpg.Pool, policy_id: int) -> Policy:
    number = await pool.fetchval("select policy_number from desk.policies where id = $1", policy_id)
    return await find_policy(pool, compact(number))


async def bordereau(pool: asyncpg.Pool, sandbox_id: UUID) -> list[dict]:
    return await _rows(
        pool,
        """
        select a.id, a.number, p.policy_number, p.holder_name, p.broker_name, old.plate as old_plate,
               new.plate as new_plate, new.make, new.model, new.mass_kg, new.list_price_eur, a.effective_date,
               a.decided_at, a.ruleset_version, a.underwriter
        from desk.amendments a
        join desk.policies p on p.id = a.policy_id
        join desk.vehicles old on old.id = p.vehicle_id
        join desk.vehicles new on new.id = a.new_vehicle_id
        where a.sandbox_id = $1 and a.status in ('accepted', 'approved')
        order by a.decided_at
        """,
        sandbox_id,
    )


async def clean_up(pool: asyncpg.Pool) -> dict:
    """Runs daily. Also keeps a free Supabase project from pausing."""
    async with pool.acquire() as connection, connection.transaction():
        removed = await connection.fetch(
            "delete from desk.sandboxes where created_at < now() - interval '7 days' returning id"
        )
        await connection.execute("delete from desk.usage_events where created_at < now() - interval '2 days'")
        await connection.execute(
            "delete from desk.extraction_cache where created_at < now() - interval '7 days'"
        )
    return {"sandboxes_removed": len(removed)}


async def _rows(pool: asyncpg.Pool, query: str, *args) -> list[dict]:
    return [dict(row) for row in await pool.fetch(query, *args)]
