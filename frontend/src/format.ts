import type { Status } from "./api";

export const STATUS_LABELS: Record<Status, string> = {
  accepted: "Accepted by the rules",
  referred: "Waiting for an underwriter",
  info_requested: "Waiting for the broker",
  approved: "Approved by underwriter",
  declined: "Declined",
};

export const date = (value: string) =>
  new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

export const time = (value: string) =>
  new Date(value).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
