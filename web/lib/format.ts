/** Dates and numbers as people read them (ui-ux §9): IST, written out, e.g. "Tue 10 Mar, 10:30 am". */

export const IST = "Asia/Kolkata";

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  const day = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: IST }).format(date);
  const time = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", hour12: true, timeZone: IST })
    .format(date)
    .toLowerCase();
  return `${day.replace(",", "")}, ${time}`;
}

/** The day alone, e.g. "Wed 9 Dec 2026". */
export function formatDay(iso: string): string {
  return new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: IST }).format(new Date(iso)).replace(",", "");
}

/** "1 student", "3 students". */
export function count(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;
}

/**
 * The department's group number, from the team code: "MJ26-IT-007" → 7. Codes are numbered in the department's own
 * group order (the IT list for 9 December 2026 was imported in group order), so "Group 7" is what judges and the
 * department call it; the code stays as the portal's reference.
 */
export function groupNumber(code: string | null | undefined): number | null {
  const match = /-(\d+)$/.exec(code ?? "");
  return match ? Number(match[1]) : null;
}

/** "Group 7", or the code itself when it has no number. */
export function groupName(code: string | null | undefined): string {
  const n = groupNumber(code);
  return n === null ? (code ?? "") : `Group ${n}`;
}

/** "Groups 1–14" for a panel's teams (in any order), "Group 3" for one, "" for none. */
export function groupRange(codes: (string | null | undefined)[]): string {
  const numbers = codes.map(groupNumber).filter((n): n is number => n !== null).sort((a, b) => a - b);
  if (numbers.length === 0) return "";
  if (numbers.length === 1) return `Group ${numbers[0]}`;
  const contiguous = numbers.every((n, i) => i === 0 || n === numbers[i - 1] + 1);
  return contiguous ? `Groups ${numbers[0]}–${numbers[numbers.length - 1]}` : `Groups ${numbers.join(", ")}`;
}
