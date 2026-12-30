import { type ReactNode, useEffect, useState } from "react";
import { api, type Case, type Field, type Vehicle } from "./api";
import { date, STATUS_LABELS, time } from "./format";

const FIELD_LABELS: Record<Field["name"], string> = {
  policy_number: "Policy number",
  current_plate: "Current plate",
  new_plate: "New plate",
  effective_date: "Start date",
};

const OUTCOME_MARKS = { pass: "✓", refer: "!", ask: "?", not_run: "–" };
const OUTCOME_LABELS = { pass: "Passed", refer: "Needs underwriter", ask: "Needs broker", not_run: "Not run" };

/** Marks the quoted spans. Positions count characters, not UTF-16 units, hence Array.from. */
function highlight(text: string, fields: Field[], source: Field["source"], active: string | null) {
  const characters = Array.from(text);
  const spans = fields
    .filter((f) => f.traced && f.source === source)
    .sort((a, b) => a.start_pos! - b.start_pos!);
  const parts: ReactNode[] = [];
  let done = 0;
  for (const span of spans) {
    if (span.start_pos! < done) continue;
    parts.push(characters.slice(done, span.start_pos!).join(""));
    parts.push(
      <mark key={span.name} className={active === span.name ? "active" : ""} title={FIELD_LABELS[span.name]}>
        {characters.slice(span.start_pos!, span.end_pos!).join("")}
      </mark>,
    );
    done = span.end_pos!;
  }
  parts.push(characters.slice(done).join(""));
  return parts;
}

export function CaseView({ id }: { id: string }) {
  const [data, setData] = useState<Case | null>(null);
  const [error, setError] = useState("");
  const [active, setActive] = useState<string | null>(null);

  useEffect(() => {
    api.case(id).then(setData).catch((e: Error) => setError(e.message));
  }, [id]);

  if (error) return <p className="error">{error}</p>;
  if (!data) return <p className="muted">Loading the case…</p>;

  return (
    <>
      <section className="case-head">
        <code>{data.reference}</code>
        <h1>{data.policy?.holder_name ?? data.sender}</h1>
        <span className={`badge ${data.status}`}>{STATUS_LABELS[data.status]}</span>
        <p>{data.summary}</p>
      </section>

      <div className="columns">
        <section className="card">
          <span className="eyebrow">The email</span>
          <p className="muted">From {data.sender}</p>
          <h3>{highlight(data.subject, data.fields, "subject", active)}</h3>
          <pre className="email">{highlight(data.body, data.fields, "body", active)}</pre>
          {data.fields.length > 0 && (
            <dl className="fields">
              {data.fields.map((field) => (
                <div
                  key={field.name}
                  tabIndex={0}
                  onMouseEnter={() => setActive(field.name)}
                  onMouseLeave={() => setActive(null)}
                  onFocus={() => setActive(field.name)}
                  onBlur={() => setActive(null)}
                >
                  <dt>{FIELD_LABELS[field.name]}</dt>
                  <dd>
                    {field.value ? <code>{field.value}</code> : <span className="muted">Not stated</span>}
                    {field.value && !field.traced && <span className="warn"> Not found in the email, so ignored</span>}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </section>

        <section className="card">
          <span className="eyebrow">Checks · rules version {data.ruleset_version}</span>
          <ol className="rules">
            {data.rules.map((rule) => (
              <li key={rule.code} className={rule.outcome}>
                <span className="mark" role="img" aria-label={OUTCOME_LABELS[rule.outcome]}>
                  {OUTCOME_MARKS[rule.outcome]}
                </span>
                <div>
                  <strong>{rule.title}</strong>
                  <div className="muted">{rule.detail}</div>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </div>

      {data.policy && data.new_vehicle && <Comparison old={data.policy.vehicle} next={data.new_vehicle} />}
      {data.status === "referred" && <Underwrite data={data} onDecided={setData} />}

      <div className="columns">
        <section className="card">
          <span className="eyebrow">Reply to the broker · draft, not sent</span>
          <pre className="email">{data.reply_draft}</pre>
        </section>
        <section className="card">
          <span className="eyebrow">Audit trail</span>
          <ol className="audit">
            {data.audit.map((event, index) => (
              <li key={index}>
                <time>{time(event.occurred_at)}</time>
                <div>
                  <strong>{event.action}</strong> · {event.actor}
                  <div className="muted">{event.detail}</div>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </div>

      <p>
        <a href="#/">← Back to the inbox</a>
      </p>
    </>
  );
}

function Comparison({ old, next }: { old: Vehicle; next: Vehicle }) {
  const rows: [string, (v: Vehicle) => string][] = [
    ["Plate", (v) => v.plate],
    ["Make and model", (v) => `${v.make} ${v.model.replace(v.make, "").trim()}`],
    ["Registered as", (v) => v.category],
    ["First registered", (v) => (v.first_registered ? date(v.first_registered) : "Unknown")],
    ["Weight", (v) => (v.mass_kg ? `${v.mass_kg.toLocaleString("en-GB")} kg` : "Unknown")],
    ["List price", (v) => (v.list_price_eur ? `€${v.list_price_eur.toLocaleString("en-GB")}` : "Unknown")],
  ];
  return (
    <section className="card">
      <span className="eyebrow">Vehicles · RDW register, checked {date(next.fetched_at)}</span>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th />
              <th>Insured now</th>
              <th>Requested</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, value]) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                <td>{value(old)}</td>
                <td>{value(next)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Underwrite({ data, onDecided }: { data: Case; onDecided: (next: Case) => void }) {
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function decide(decision: "approve" | "decline") {
    setBusy(true);
    setError("");
    try {
      onDecided(await api.decide(data.id, decision, name, note));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  const named = name.trim().length >= 2;
  return (
    <section className="card underwrite">
      <span className="eyebrow">Your turn · you are the underwriter</span>
      <p>{data.approval_blocked ?? "Approving uses your authority, so your name goes on the record."}</p>
      <div className="row">
        <label>
          Your name
          <input value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="grow">
          Note (optional)
          <input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
        </label>
      </div>
      <div className="row">
        <button disabled={busy || !named || data.approval_blocked !== null} onClick={() => void decide("approve")}>
          Approve
        </button>
        <button className="quiet" disabled={busy || !named} onClick={() => void decide("decline")}>
          Decline
        </button>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
