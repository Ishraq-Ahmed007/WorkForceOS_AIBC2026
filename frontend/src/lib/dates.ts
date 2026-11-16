/**
 * Parse a timestamp from the API. The backend stores UTC, and SQLite returns
 * timestamps without a time zone, so a value without one is treated as UTC
 * (otherwise the browser would read it as local time and show the wrong hour).
 */
export function apiDate(value: string): Date {
  const hasZone = /(?:[zZ]|[+-]\d{2}:?\d{2})$/.test(value);
  return new Date(hasZone ? value : `${value}Z`);
}
