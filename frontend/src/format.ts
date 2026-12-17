import type { Range } from "./api";

export const formatValue = (value: number) => value.toFixed(1);

const time = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
const timeWithSeconds = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });
const weekday = new Intl.DateTimeFormat(undefined, { weekday: "short" });
const dayAndTime = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  hour: "2-digit",
  minute: "2-digit",
});
const dateAndTime = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export const formatTimeWithSeconds = (iso: string) => timeWithSeconds.format(new Date(iso));
export const formatDate = (iso: string) => dateAndTime.format(new Date(iso));

/** The moment under the pointer on a chart. */
export function formatMoment(ms: number, range: Range): string {
  if (range === "15m") return timeWithSeconds.format(ms);
  return (range === "1h" ? time : dayAndTime).format(ms);
}

export const formatAxis = (ms: number, range: Range) =>
  (range === "7d" ? weekday : time).format(ms);

export function formatAgo(iso: string): string {
  const seconds = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
  if (seconds < 5) return "just now";
  if (seconds < 60) return `${seconds} seconds ago`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return minutes === 1 ? "1 minute ago" : `${minutes} minutes ago`;
  return formatDate(iso);
}
