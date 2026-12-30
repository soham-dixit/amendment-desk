# Amendment Desk

**Live demo:** https://amendment-desk.vercel.app

A broker emails a licence plate change. This demo reads it, checks it, decides it and records it, without anyone
retyping a field.

## How it works

| Step | What happens | Where |
| --- | --- | --- |
| Read | Claude (Sonnet 5.6 by default, set by `ANTHROPIC_MODEL`) returns each value with the quote it came from | `backend/app/extraction.py` |
| Trace | Code finds every quote in the email, or rejects the value | `backend/app/extraction.py` |
| Verify | The vehicle is looked up in the Dutch RDW register | `backend/app/registry.py` |
| Decide | Versioned Python rules apply the mandate. The model never decides | `backend/app/rules.py` |
| Record | Case, evidence and append-only audit log, in one transaction | `backend/app/repository.py` |

If Claude or RDW is unavailable, the case goes to a person. It is never accepted on a guess.

FastAPI, PostgreSQL, React, TypeScript, Claude. Design notes are in [docs/design.md](docs/design.md).

## Run it

You need Python 3.13+, [uv](https://docs.astral.sh/uv/), Node 22+ and a Postgres database.

Copy `.env.example` to `.env` and fill it in. For Claude: `ant auth login` or set `ANTHROPIC_API_KEY`
([ant CLI](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

```bash
cd backend
uv sync
uv run python -m scripts.migrate
uv run uvicorn main:app --reload
```

```bash
cd frontend
npm install
npm run dev
```

## Test

The API tests drop and recreate the `desk` schema, so point them at a throwaway database.

```bash
cd backend
TEST_DATABASE_URL=postgresql://localhost/desk_test uv run pytest
```

## Demo limits

Cases are private to your browser and deleted after 7 days. Seeded policies never change, so every visitor starts
from the same place. No login, attachments, outgoing email or premium calculation.
