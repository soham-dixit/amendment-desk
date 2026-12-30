export type Status = "accepted" | "referred" | "info_requested" | "approved" | "declined";

export interface Email {
  sender: string;
  subject: string;
  body: string;
}

export interface Sample extends Email {
  key: string;
  title: string;
  hint: string;
}

export interface PolicySummary {
  policy_number: string;
  holder_name: string;
  broker_name: string;
  broker_email: string;
  ends_on: string;
  plate: string;
  make: string;
  model: string;
}

export interface CaseSummary {
  id: string;
  reference: string;
  subject: string;
  sender: string;
  holder_name: string | null;
  status: Status;
  summary: string;
  received_at: string;
}

export interface Desk {
  samples: Sample[];
  policies: PolicySummary[];
  cases: CaseSummary[];
}

export interface Field {
  name: "policy_number" | "current_plate" | "new_plate" | "effective_date";
  value: string | null;
  quote: string | null;
  source: "subject" | "body" | null;
  start_pos: number | null;
  end_pos: number | null;
  traced: boolean;
}

export interface Rule {
  code: string;
  title: string;
  outcome: "pass" | "refer" | "ask" | "not_run";
  detail: string;
}

export interface Vehicle {
  plate: string;
  category: string;
  make: string;
  model: string;
  colour: string | null;
  first_registered: string | null;
  mass_kg: number | null;
  list_price_eur: number | null;
  fetched_at: string;
}

export interface Case extends Email {
  id: string;
  reference: string;
  status: Status;
  summary: string;
  reply_draft: string;
  ruleset_version: string;
  effective_date: string | null;
  underwriter: string | null;
  received_at: string;
  fields: Field[];
  rules: Rule[];
  audit: { actor: string; action: string; detail: string; occurred_at: string }[];
  policy: { policy_number: string; holder_name: string; vehicle: Vehicle } | null;
  new_vehicle: Vehicle | null;
  approval_blocked: string | null;
}

export interface BordereauRow {
  id: string;
  reference: string;
  policy_number: string;
  holder_name: string;
  broker_name: string;
  old_plate: string;
  new_plate: string;
  effective_date: string;
  decided_at: string;
  ruleset_version: string;
  underwriter: string | null;
}

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const detail = error?.detail;
    if (typeof detail === "string") throw new Error(detail);
    if (Array.isArray(detail)) throw new Error("Please check the sender address and the message.");
    throw new Error("The server did not answer. Please try again in a moment.");
  }
  return response.json() as Promise<T>;
}

export const api = {
  desk: () => request<Desk>("/api/desk"),
  case: (id: string) => request<Case>(`/api/cases/${id}`),
  send: ({ sender, subject, body }: Email) => request<Case>("/api/cases", { sender, subject, body }),
  decide: (id: string, decision: "approve" | "decline", underwriter: string, note: string) =>
    request<Case>(`/api/cases/${id}/decision`, { decision, underwriter, note }),
  bordereau: () => request<BordereauRow[]>("/api/bordereau"),
};
