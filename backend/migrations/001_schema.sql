-- A dedicated schema keeps these tables out of Supabase's auto-generated public API.
create schema if not exists desk;

-- What the RDW register said, and when. Rows are never updated, so a past decision always
-- points at the exact data it was based on. The newest row per plate doubles as the cache.
create table desk.vehicles (
    id               bigint generated always as identity primary key,
    plate            text        not null check (plate ~ '^[A-Z0-9]{6}$'),
    category         text        not null,
    make             text        not null,
    model            text        not null,
    colour           text,
    first_registered date,
    mass_kg          integer     check (mass_kg > 0),
    list_price_eur   integer     check (list_price_eur > 0),
    export_flag      boolean     not null default false,
    fetched_at       timestamptz not null default now()
);
create index vehicles_plate_latest on desk.vehicles (plate, fetched_at desc);

create table desk.policies (
    id            bigint generated always as identity primary key,
    policy_number text    not null unique,
    holder_name   text    not null,
    broker_name   text    not null,
    broker_email  text    not null check (broker_email = lower(broker_email)),
    starts_on     date    not null,
    ends_on       date    not null,
    vehicle_id    bigint  not null references desk.vehicles,
    check (ends_on > starts_on)
);

create table desk.sandboxes (
    id         uuid        primary key default gen_random_uuid(),
    created_at timestamptz not null default now()
);

create table desk.amendments (
    id              uuid        primary key default gen_random_uuid(),
    number          bigint      generated always as identity unique,
    sandbox_id      uuid        not null references desk.sandboxes on delete cascade,
    sender          text        not null,
    subject         text        not null,
    body            text        not null check (length(body) <= 4000),
    status          text        not null check (status in
                        ('accepted', 'referred', 'info_requested', 'approved', 'declined')),
    summary         text        not null,
    reply_draft     text        not null,
    ruleset_version text        not null,
    policy_id       bigint      references desk.policies,
    new_vehicle_id  bigint      references desk.vehicles,
    effective_date  date,
    underwriter     text,
    received_at     timestamptz not null,
    decided_at      timestamptz,
    -- Nothing reaches the insurer half-filled, and authority always has a name on it.
    check (status not in ('accepted', 'approved')
           or (policy_id is not null and new_vehicle_id is not null and effective_date is not null)),
    check ((status in ('approved', 'declined')) = (underwriter is not null))
);
create index amendments_by_sandbox on desk.amendments (sandbox_id, received_at desc);

create table desk.extracted_fields (
    amendment_id uuid    not null references desk.amendments on delete cascade,
    name         text    not null,
    value        text,
    quote        text,
    source       text    check (source in ('subject', 'body')),
    start_pos    integer,
    end_pos      integer,
    traced       boolean not null,
    primary key (amendment_id, name)
);

create table desk.rule_results (
    amendment_id uuid     not null references desk.amendments on delete cascade,
    position     smallint not null,
    code         text     not null,
    title        text     not null,
    outcome      text     not null check (outcome in ('pass', 'refer', 'ask', 'not_run')),
    detail       text     not null,
    primary key (amendment_id, position)
);

create table desk.audit_events (
    id           bigint generated always as identity primary key,
    amendment_id uuid        not null references desk.amendments on delete cascade,
    actor        text        not null,
    action       text        not null,
    detail       text        not null,
    occurred_at  timestamptz not null
);
create index audit_events_by_amendment on desk.audit_events (amendment_id, id);

-- Append-only: events only disappear together with the sandboxed case they belong to.
create function desk.protect_audit_events() returns trigger language plpgsql as $$
begin
    if tg_op = 'DELETE' and not exists (select 1 from desk.amendments where id = old.amendment_id) then
        return old;
    end if;
    raise exception 'audit_events is append-only';
end $$;
create trigger audit_events_append_only before update or delete on desk.audit_events
    for each row execute function desk.protect_audit_events();

-- Same email on the same day gives the same extraction, without paying for it twice.
create table desk.extraction_cache (
    content_hash text        primary key,
    result       jsonb       not null,
    created_at   timestamptz not null default now()
);

create table desk.usage_events (
    id         bigint generated always as identity primary key,
    sandbox_id uuid        not null,
    ip_hash    text        not null,
    used_model boolean     not null,
    created_at timestamptz not null default now()
);
create index usage_events_recent on desk.usage_events (created_at);
