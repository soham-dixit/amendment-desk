import csv
import hashlib
import hmac
import io
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Annotated, Literal
from uuid import UUID

import asyncpg
from fastapi import Cookie, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

from . import repository as repo
from . import service
from .config import get_settings
from .extraction import ClaudeExtractor
from .models import Email
from .registry import RdwRegistry
from .samples import build_samples

COOKIE = "desk_sandbox"
WEEK = 7 * 24 * 60 * 60


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    # Supabase's transaction pooler cannot hold prepared statements between queries.
    app.state.pool = await asyncpg.create_pool(
        settings.database_url, min_size=0, max_size=5, statement_cache_size=0, command_timeout=15
    )
    app.state.extractor = ClaudeExtractor(settings.anthropic_api_key, settings.anthropic_model)
    app.state.registry = RdwRegistry()
    yield
    await app.state.registry.close()
    await app.state.pool.close()


app = FastAPI(
    title="Amendment Desk", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan
)

Sandbox = Annotated[UUID | None, Cookie(alias=COOKIE)]
Line = StringConstraints(strip_whitespace=True, max_length=200)


class NewCase(BaseModel):
    sender: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^@\s]+@[^@\s]+$")
    ]
    subject: Annotated[str, Line] = ""
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class Decision(BaseModel):
    decision: Literal["approve", "decline"]
    underwriter: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


@app.get("/api/health")
async def health(request: Request) -> dict:
    await request.app.state.pool.fetchval("select 1")
    return {"status": "ok"}


@app.get("/api/desk")
async def desk(request: Request, sandbox: Sandbox = None) -> dict:
    """Everything the inbox needs in one call."""
    pool = request.app.state.pool
    samples = [
        {"key": key, "title": sample["title"], "hint": sample["hint"], **asdict(sample["email"])}
        for key, sample in build_samples(service.today()).items()
    ]
    cases = await repo.list_cases(pool, sandbox) if sandbox else []
    return {
        "samples": samples,
        "policies": await repo.list_policies(pool),
        "cases": [_with_reference(case) for case in cases],
    }


@app.post("/api/cases", status_code=201)
async def create_case(new: NewCase, request: Request, response: Response, sandbox: Sandbox = None) -> dict:
    state, settings = request.app.state, get_settings()
    sandbox_id = await repo.ensure_sandbox(state.pool, sandbox)
    if sandbox_id != sandbox:
        secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(
            COOKIE, str(sandbox_id), max_age=WEEK, httponly=True, samesite="lax", secure=secure
        )
    try:
        case_id = await service.process_email(
            state.pool,
            state.extractor,
            state.registry,
            sandbox_id,
            _ip_hash(request),
            (settings.sandbox_hourly_limit, settings.ip_hourly_limit, settings.daily_model_limit),
            Email(new.sender, new.subject, new.body),
        )
    except repo.LimitReached as error:
        raise HTTPException(429, str(error)) from error
    return await _case(request, sandbox_id, case_id)


@app.get("/api/cases/{case_id}")
async def read_case(case_id: UUID, request: Request, sandbox: Sandbox = None) -> dict:
    return await _case(request, sandbox, case_id)


@app.post("/api/cases/{case_id}/decision")
async def decide_case(case_id: UUID, decision: Decision, request: Request, sandbox: Sandbox = None) -> dict:
    case = await _find(request, sandbox, case_id)
    try:
        await service.underwrite(
            request.app.state.pool, case, decision.decision == "approve", decision.underwriter, decision.note
        )
    except service.CannotDecide as error:
        raise HTTPException(409, str(error)) from error
    return await _case(request, sandbox, case_id)


@app.get("/api/bordereau")
async def read_bordereau(request: Request, sandbox: Sandbox = None) -> list[dict]:
    rows = await repo.bordereau(request.app.state.pool, sandbox) if sandbox else []
    return [_with_reference(row) for row in rows]


@app.get("/api/bordereau.csv")
async def export_bordereau(request: Request, sandbox: Sandbox = None) -> Response:
    columns = {
        "reference": "Reference",
        "policy_number": "Policy",
        "holder_name": "Policyholder",
        "broker_name": "Broker",
        "old_plate": "Old plate",
        "new_plate": "New plate",
        "make": "Make",
        "model": "Model",
        "mass_kg": "Weight (kg)",
        "list_price_eur": "List price (EUR)",
        "effective_date": "Effective date",
        "decided_at": "Decided at",
        "ruleset_version": "Rules version",
        "underwriter": "Underwriter",
    }
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns.values())
    for row in await read_bordereau(request, sandbox):
        writer.writerow([_cell(row[key]) for key in columns])
    return Response(
        "\ufeff" + buffer.getvalue(),  # The marker makes Excel read it as UTF-8
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="bordereau.csv"'},
    )


@app.get("/api/cron/clean-up", include_in_schema=False)
async def clean_up(request: Request) -> dict:
    secret = get_settings().cron_secret
    given = request.headers.get("authorization", "")
    if not secret or not hmac.compare_digest(given.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(401, "Unauthorized")
    return await repo.clean_up(request.app.state.pool)


async def _find(request: Request, sandbox: UUID | None, case_id: UUID) -> dict:
    case = await repo.get_case(request.app.state.pool, sandbox, case_id) if sandbox else None
    if case is None:
        raise HTTPException(404, "Case not found")
    return case


async def _case(request: Request, sandbox: UUID | None, case_id: UUID) -> dict:
    pool = request.app.state.pool
    case = await _find(request, sandbox, case_id)
    policy = await repo.get_policy(pool, case["policy_id"]) if case["policy_id"] else None
    vehicle = await repo.get_vehicle(pool, case["new_vehicle_id"]) if case["new_vehicle_id"] else None
    case |= {
        "policy": asdict(policy) if policy else None,
        "new_vehicle": asdict(vehicle) if vehicle else None,
        "approval_blocked": service.blocked_from_approval(case) if case["status"] == "referred" else None,
    }
    for internal in ("sandbox_id", "policy_id", "new_vehicle_id"):
        del case[internal]
    return _with_reference(case)


def _with_reference(row: dict) -> dict:
    return {"reference": f"AM-{row['number']:05d}"} | {
        key: value for key, value in row.items() if key != "number"
    }


def _cell(value: object) -> str:
    """Stop spreadsheets from running a visitor's text as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def _ip_hash(request: Request) -> str:
    # Vercel overwrites this header, so visitors cannot forge it there.
    address = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    address = address or (request.client.host if request.client else "unknown")
    return hashlib.sha256(f"{get_settings().cron_secret or ''}:{address}".encode()).hexdigest()
