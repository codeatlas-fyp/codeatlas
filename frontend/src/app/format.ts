// Presentation-only formatting. React may format dates and shorten hashes (plan §3).

const pad = (value: number) => String(value).padStart(2, "0");

/** "2026-10-04 04:00 UTC", the same shape as Jinja's fmt_time. Unparseable input is returned as is. */
export function formatUtc(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())} UTC`;
}

/** First `length` characters followed by an ellipsis when the value is longer. */
export function shortHash(value: string, length = 12): string {
  return value.length > length ? `${value.slice(0, length)}…` : value;
}

/** "Saturday · 5 December 2026" for the Overview eyebrow. */
export function dayLabel(date: Date): string {
  const weekday = new Intl.DateTimeFormat("en-GB", { weekday: "long" }).format(date);
  const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" }).format(date);
  return `${weekday} · ${day}`;
}
