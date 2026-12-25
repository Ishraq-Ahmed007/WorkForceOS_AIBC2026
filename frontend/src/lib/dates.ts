/**
 * Parse a timestamp from the API. The backend stores UTC, and SQLite returns
 * timestamps without a time zone, so a value without one is treated as UTC
 * (otherwise the browser would read it as local time and show the wrong hour).
 */
export function apiDate(value: string): Date {
  const hasZone = /(?:[zZ]|[+-]\d{2}:?\d{2})$/.test(value);
  return new Date(hasZone ? value : `${value}Z`);
}

const DAY = 24 * 60 * 60 * 1000;

function startOfDay(d: Date) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

/**
 * A due date as a short date, e.g. "18 Dec". Due dates are calendar days (stored as the end of that
 * day in UTC), so the day itself is read: converting to local time would show the next day in Dhaka.
 */
export function shortDate(value: string) {
  return new Date(`${value.slice(0, 10)}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

/** The local day of a moment (someone joined, a key expires), e.g. "18 Dec". For due dates use shortDate. */
export function shortDay(value: string) {
  return apiDate(value).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

/** A YYYY-MM-DD day in full, the same in every time zone: "Thu 31 Dec" (with the year if it isn't this one). */
export function calendarDate(value: string, now = new Date()) {
  const day = new Date(`${value.slice(0, 10)}T00:00:00`);
  return day.toLocaleDateString(undefined, {
    weekday: "short", day: "numeric", month: "short", year: day.getFullYear() === now.getFullYear() ? undefined : "numeric",
  });
}

/** How far a due date is from today: "today", "tomorrow", "in 5 days", "2 days late". */
export function dueText(value: string, now = new Date()) {
  const days = Math.round((startOfDay(new Date(`${value.slice(0, 10)}T00:00:00`)) - startOfDay(now)) / DAY);
  if (days === 0) return "today";
  if (days === 1) return "tomorrow";
  if (days === -1) return "1 day late";
  return days > 0 ? `in ${days} days` : `${-days} days late`;
}

/** Days until a due date (negative when late). */
export function daysUntil(value: string, now = new Date()) {
  return Math.round((startOfDay(new Date(`${value.slice(0, 10)}T00:00:00`)) - startOfDay(now)) / DAY);
}

/** A past moment in words: "just now", "5 min ago", "3 h ago", "yesterday", else the date. */
export function timeAgo(value: string, now = new Date()) {
  const then = apiDate(value);
  const seconds = Math.round((now.getTime() - then.getTime()) / 1000);
  if (seconds < 45) return "just now";
  if (seconds < 3600) return `${Math.max(1, Math.round(seconds / 60))} min ago`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)} h ago`;
  const days = Math.round((startOfDay(now) - startOfDay(then)) / DAY);
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return then.toLocaleDateString(undefined, { day: "numeric", month: "short", year: then.getFullYear() === now.getFullYear() ? undefined : "numeric" });
}
