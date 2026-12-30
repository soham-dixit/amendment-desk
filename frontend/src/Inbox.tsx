import { type FormEvent, useEffect, useState } from "react";
import { api, type Desk, type Email } from "./api";
import { date, STATUS_LABELS } from "./format";

const EMPTY: Email = { sender: "sanne@vandijk.example", subject: "", body: "" };

export function Inbox() {
  const [desk, setDesk] = useState<Desk | null>(null);
  const [draft, setDraft] = useState<Email>(EMPTY);
  const [sending, setSending] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.desk().then(setDesk).catch((e: Error) => setError(e.message));
  }, []);

  async function send(key: string, email: Email) {
    setSending(key);
    setError("");
    try {
      const result = await api.send(email);
      window.location.hash = `#/cases/${result.id}`;
    } catch (e) {
      setError((e as Error).message);
      setSending(null);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void send("own", draft);
  }

  return (
    <>
      <section className="hero">
        <h1>Plate changes, without the retyping.</h1>
        <p>
          A broker writes an email. Claude reads it and shows where every value came from, the RDW register confirms the
          vehicle, and plain code applies the mandate. The model never decides.
        </p>
      </section>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!desk && !error && <p className="muted">Loading the desk…</p>}

      {desk && (
        <>
          <h2>Three emails to try</h2>
          <div className="grid">
            {desk.samples.map((sample) => (
              <article className="card sample" key={sample.key}>
                <span className="eyebrow">{sample.hint}</span>
                <h3>{sample.title}</h3>
                <p className="muted">From {sample.sender}</p>
                <pre className="email preview">{sample.body}</pre>
                <div className="row">
                  <button disabled={sending !== null} onClick={() => void send(sample.key, sample)}>
                    {sending === sample.key ? "Reading…" : "Send to the desk"}
                  </button>
                  <button
                    className="quiet"
                    onClick={() => {
                      setDraft({ sender: sample.sender, subject: sample.subject, body: sample.body });
                      document.getElementById("compose")?.scrollIntoView({ behavior: "smooth" });
                    }}
                  >
                    Edit first
                  </button>
                </div>
              </article>
            ))}
          </div>

          <h2 id="compose">Or write your own</h2>
          <div className="compose">
            <form className="card" onSubmit={submit}>
              <label>
                From
                <input
                  type="email"
                  required
                  maxLength={200}
                  value={draft.sender}
                  onChange={(e) => setDraft({ ...draft, sender: e.target.value })}
                />
              </label>
              <label>
                Subject
                <input
                  maxLength={200}
                  value={draft.subject}
                  onChange={(e) => setDraft({ ...draft, subject: e.target.value })}
                />
              </label>
              <label>
                Message
                <textarea
                  required
                  rows={9}
                  maxLength={4000}
                  placeholder="English or Dutch. Try leaving something out, or backdating the change."
                  value={draft.body}
                  onChange={(e) => setDraft({ ...draft, body: e.target.value })}
                />
              </label>
              <button disabled={sending !== null}>{sending === "own" ? "Reading…" : "Send to the desk"}</button>
            </form>

            <aside className="card">
              <span className="eyebrow">Policies in this demo</span>
              {desk.policies.map((policy) => (
                <div className="policy" key={policy.policy_number}>
                  <code>{policy.policy_number}</code> {policy.holder_name}
                  <div className="muted">
                    {policy.broker_email} · <code>{policy.plate}</code> · until {date(policy.ends_on)}
                  </div>
                </div>
              ))}
              <p className="muted">
                Plates to try: <code>J-230-KK</code> a compact car, <code>GZS-97-K</code> a heavy SUV,{" "}
                <code>00-BXD-2</code> a truck.
              </p>
            </aside>
          </div>

          <h2>Your cases</h2>
          {desk.cases.length === 0 ? (
            <p className="muted">Nothing yet. Send one of the emails above. Cases are private to this browser.</p>
          ) : (
            <ul className="card cases">
              {desk.cases.map((item) => (
                <li key={item.id}>
                  <a href={`#/cases/${item.id}`}>
                    <code>{item.reference}</code>
                    <span>{item.holder_name ?? item.sender}</span>
                    <span className={`badge ${item.status}`}>{STATUS_LABELS[item.status]}</span>
                  </a>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </>
  );
}
