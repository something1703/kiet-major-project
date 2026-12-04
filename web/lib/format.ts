/** Dates and numbers as people read them (ui-ux §9): IST, written out, e.g. "Tue 10 Mar, 10:30 am". */

const IST = "Asia/Kolkata";

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  const day = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: IST }).format(date);
  const time = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", hour12: true, timeZone: IST })
    .format(date)
    .toLowerCase();
  return `${day.replace(",", "")}, ${time}`;
}

/** "1 student", "3 students". */
export function count(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;
}
