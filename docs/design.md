# Amendment Desk: design and build plan

Approved 2026-12-31.

## Purpose

A small, working demo of a plate-change workflow. It handles three cases: one email inside the mandate, one
outside it, and one where the broker forgot something.

## Flow

1. **Extract.** Claude (Sonnet 5.6 by default, set by `ANTHROPIC_MODEL`) returns the request type, plates, policy number and effective date, each with a verbatim quote.
2. **Trace.** Code locates every quote in the email. A value that cannot be traced is rejected.
3. **Check the policy.** In force, sender is the broker of record, effective date in range.
4. **Check the register.** Live RDW lookup, reused for 24 hours.
5. **Decide.** Versioned Python rules. The model never decides.
6. **Record.** Case, fields, rule results and audit events are written in one transaction.

## Outcomes

| Status | When |
| --- | --- |
| `accepted` | Every rule passes |
| `referred` | A rule needs an underwriter, or a dependency failed |
| `info_requested` | The broker left something out, or gave a plate or policy that does not exist |
| `approved` / `declined` | A named underwriter decided a referred case |

A sender who is not the broker of record is always referred. They never get a reply asking for policy details.

## Mandate rules (version 2026-12)

- Same vehicle category as the current vehicle
- Kerb weight at most 25% above the current vehicle
- List price at most 25% above the current vehicle
- Not flagged for export
- Effective date from today to 90 days ahead

## Failure behaviour

If Claude or RDW is unavailable the case is referred, never accepted. Email text is untrusted input: it can only
influence quoted fields, never the decision.

## Limits

4,000 characters per email; hourly limits per visitor and per IP address; a daily cap across the whole demo.
Sandboxes are deleted after 7 days.

## Out of scope

Login, file uploads, sending email, premium calculation, KVK lookup.

## Build plan

1. Schema, seed data and migration script
2. Backend: extraction, registry, rules, service, API
3. Tests for the parts where being wrong matters: rules, tracing, the API flow, dependency failure
4. Frontend: inbox, case, bordereau
5. Local check end to end, then deploy after sign-off
