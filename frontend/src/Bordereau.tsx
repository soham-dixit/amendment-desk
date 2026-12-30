import { useEffect, useState } from "react";
import { api, type BordereauRow } from "./api";
import { date } from "./format";

export function BordereauView() {
  const [rows, setRows] = useState<BordereauRow[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.bordereau().then(setRows).catch((e: Error) => setError(e.message));
  }, []);

  return (
    <>
      <section className="hero">
        <h1>Bordereau</h1>
        <p>Every accepted change, ready for the insurer. Nobody types it in a second time.</p>
      </section>

      {error && <p className="error">{error}</p>}
      {!rows && !error && <p className="muted">Loading…</p>}
      {rows?.length === 0 && (
        <p className="muted">
          No accepted changes yet. <a href="#/">Send an email from the inbox.</a>
        </p>
      )}
      {rows && rows.length > 0 && (
        <section className="card">
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {["Case", "Policy", "Policyholder", "Old plate", "New plate", "From", "Rules", "Authority"].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <a href={`#/cases/${row.id}`}>{row.reference}</a>
                    </td>
                    <td>{row.policy_number}</td>
                    <td>{row.holder_name}</td>
                    <td>
                      <code>{row.old_plate}</code>
                    </td>
                    <td>
                      <code>{row.new_plate}</code>
                    </td>
                    <td>{date(row.effective_date)}</td>
                    <td>{row.ruleset_version}</td>
                    <td>{row.underwriter ?? "Mandate rules"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <a className="button" href="/api/bordereau.csv">
            Download CSV
          </a>
        </section>
      )}
    </>
  );
}
