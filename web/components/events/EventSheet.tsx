"use client";

import { Check, Download, Search, UserCheck, UserX } from "lucide-react";
import { useMemo, useState } from "react";
import { useReason } from "@/components/useReason";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { Input, Textarea } from "@/components/ui/form";
import { ApiError, api, errorMessage } from "@/lib/api/client";
import type { EventDetail, EventRoster, RosterRow } from "@/lib/api/types";
import { eventAudience, eventPlace, eventWhen } from "@/lib/events";
import { formatDateTime } from "@/lib/format";
import { downloadTablePdf, pdfName } from "@/lib/pdf";
import { useQuery } from "@/lib/use-query";

const STATE_WORDS = { complete: "Marked", absent: "Absent", leave: "On leave", not_marked: "Not marked yet" };
const ATTENDANCE_WORDS = { present: "Present", absent: "Absent", leave: "On leave" } as const;
type Status = "present" | "absent" | "leave";

/**
 * Taking an event (docs/plan/06 §7): attendance for everyone it concerns and, for a marked event, each assessor's
 * marks. Managers also see every student's scores and total. Both sheets download as PDF.
 */
export function EventSheet({ event }: { event: EventDetail }) {
  const roster = useQuery(`roster-${event.id}`, () => api.eventRoster(event.id));
  const [filter, setFilter] = useState("");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const { ask, dialog } = useReason(roster.reload);
  const released = event.marks_released_at !== null;
  const rows = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    const all = roster.data?.students ?? [];
    return needle ? all.filter((row) => [row.name, row.roll_no, row.team].some((value) => value?.toLowerCase().includes(needle))) : all;
  }, [roster.data, filter]);

  if (roster.error) return <Notice tone="error">{roster.error}</Notice>;
  if (!roster.data) return <Loading label="Loading the roster" />;
  const sheet = roster.data;
  const unmarked = sheet.students.filter((row) => row.attendance === null);

  async function attendance(entries: { person_id: string; status: Status }[], reason?: string) {
    setMessage(null);
    try {
      roster.setData(await api.setAttendance(event.id, entries, reason));
    } catch (failure) {
      setMessage({ tone: "error", text: errorMessage(failure) });
    }
  }

  function mark(entries: { person_id: string; status: Status }[], what: string) {
    if (!released) return attendance(entries);
    ask({
      title: `Change attendance: ${what}?`,
      explanation: "The marks are already released, so the change needs a reason. It is kept in the activity log.",
      confirm: "Save attendance",
      run: (reason) => api.setAttendance(event.id, entries, reason),
    });
  }

  return (
    <Panel
      title={sheet.can_mark || sheet.sees_all_marks ? "Attendance and marks" : "Attendance"}
      id="sheet"
      description={
        event.max_marks
          ? `Out of ${Number(event.max_marks)}. A student who is absent or on leave has no marks; a student is marked once every assessor has given every criterion.`
          : "Mark each student present, absent or on leave during the event."
      }
    >
      {dialog}
      <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
        <Pill tone="green">Present {sheet.attendance.present}</Pill>
        <Pill tone="red">Absent {sheet.attendance.absent}</Pill>
        <Pill tone="amber">On leave {sheet.attendance.leave ?? 0}</Pill>
        <Pill tone="slate">Not marked {sheet.attendance.unmarked}</Pill>
        {sheet.sees_all_marks && event.max_marks && <Pill tone="navy">Marks complete {sheet.marked} of {sheet.students.length}</Pill>}
        {released && <Pill tone="sky">Marks released</Pill>}
      </div>
      <div className="mb-4 flex flex-wrap gap-3">
        {sheet.can_take_attendance && unmarked.length > 0 && (
          <Button variant="secondary" size="sm" onClick={() => mark(unmarked.map((row) => ({ person_id: row.id, status: "present" })), `${unmarked.length} not marked yet as present`)}>
            <UserCheck aria-hidden="true" className="size-4" /> Mark the rest present ({unmarked.length})
          </Button>
        )}
        <Button variant="secondary" size="sm" onClick={() => attendancePdf(event, sheet)}>
          <Download aria-hidden="true" className="size-4" /> Attendance PDF
        </Button>
        {(sheet.sees_all_marks || sheet.can_mark) && event.max_marks && (
          <Button variant="secondary" size="sm" onClick={() => marksPdf(event, sheet)}>
            <Download aria-hidden="true" className="size-4" /> {sheet.sees_all_marks ? "Marks PDF" : "My marks PDF"}
          </Button>
        )}
      </div>
      {message && (
        <div className="mb-4">
          <Notice tone={message.tone}>{message.text}</Notice>
        </div>
      )}
      <label className="relative mb-4 block max-w-sm">
        <span className="sr-only">Find a student</span>
        <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
        <Input type="search" className="pl-9" placeholder="Name, roll number or team" value={filter} onChange={(change) => setFilter(change.target.value)} />
      </label>
      {sheet.students.length === 0 && <Notice>Nobody is on this event&apos;s roster yet: it concerns no students.</Notice>}
      <ul className="space-y-3">
        {rows.map((row) => (
          <StudentRow
            key={row.id}
            event={event}
            sheet={sheet}
            row={row}
            onAttendance={(status) => mark([{ person_id: row.id, status }], `${row.name} ${status}`)}
            onSaved={roster.reload}
          />
        ))}
      </ul>
      {sheet.sees_all_marks && event.max_marks && sheet.students.length > 0 && <MarksTable event={event} sheet={sheet} />}
    </Panel>
  );
}

function StudentRow({ event, sheet, row, onAttendance, onSaved }: { event: EventDetail; sheet: EventRoster; row: RosterRow; onAttendance: (status: Status) => void; onSaved: () => void }) {
  return (
    <li className="rounded-2xl bg-white p-4 ring-1 ring-line">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold text-navy-900">{row.name}</p>
          <p className="text-sm text-muted">{[row.roll_no, row.department, row.team && `Team ${row.team}`].filter(Boolean).join(" · ")}</p>
          {row.attendance_by && row.attendance_at && (
            <p className="mt-0.5 text-xs text-muted">
              Marked {row.attendance} by {row.attendance_by}, {formatDateTime(row.attendance_at)}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          {sheet.can_take_attendance ? (
            <div role="group" aria-label={`Attendance of ${row.name}`} className="inline-flex rounded-full bg-surface p-1 ring-1 ring-line">
              <button
                type="button"
                aria-pressed={row.attendance === "present"}
                onClick={() => row.attendance !== "present" && onAttendance("present")}
                className={`inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-sm font-semibold transition ${row.attendance === "present" ? "bg-emerald-600 text-white" : "text-navy-900 hover:bg-white"}`}
              >
                <UserCheck aria-hidden="true" className="size-4" /> Present
              </button>
              <button
                type="button"
                aria-pressed={row.attendance === "absent"}
                onClick={() => row.attendance !== "absent" && onAttendance("absent")}
                className={`inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-sm font-semibold transition ${row.attendance === "absent" ? "bg-critical text-white" : "text-navy-900 hover:bg-white"}`}
              >
                <UserX aria-hidden="true" className="size-4" /> Absent
              </button>
              <button
                type="button"
                aria-pressed={row.attendance === "leave"}
                onClick={() => row.attendance !== "leave" && onAttendance("leave")}
                className={`inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-sm font-semibold transition ${row.attendance === "leave" ? "bg-amber-500 text-navy-900" : "text-navy-900 hover:bg-white"}`}
              >
                Leave
              </button>
            </div>
          ) : (
            <Pill tone={row.attendance === "present" ? "green" : row.attendance === "absent" ? "red" : row.attendance === "leave" ? "amber" : "slate"}>
              {row.attendance ? ATTENDANCE_WORDS[row.attendance] : "Not marked"}
            </Pill>
          )}
          {row.state && (
            <Pill tone={row.state === "complete" ? "navy" : "slate"}>
              {row.state === "complete" ? `${Number(row.total)} / ${Number(event.max_marks)}` : STATE_WORDS[row.state]}
            </Pill>
          )}
        </div>
      </div>
      {sheet.can_mark && row.attendance !== "absent" && row.attendance !== "leave" && <MarksEntry event={event} sheet={sheet} row={row} onSaved={onSaved} />}
    </li>
  );
}

/** One assessor's marks and remark for one student. A change after release asks for its reason. */
function MarksEntry({ event, sheet, row, onSaved }: { event: EventDetail; sheet: EventRoster; row: RosterRow; onSaved: () => void }) {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(sheet.criteria.map((c) => [c.id, row.my_marks?.[c.id] !== undefined ? String(Number(row.my_marks[c.id])) : ""])));
  const [remark, setRemark] = useState(row.my_remark ?? "");
  const [pending, setPending] = useState(false);
  const [state, setState] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const { ask, dialog } = useReason(onSaved);

  async function save(reason?: string) {
    const filled = Object.entries(values).filter(([, value]) => value.trim() !== "");
    const body = { values: Object.fromEntries(filled.map(([key, value]) => [key, Number(value)])), remark: remark.trim(), ...(reason ? { reason } : {}) };
    await api.saveEventMarks(event.id, row.id, body);
  }

  async function submit(form: React.FormEvent) {
    form.preventDefault();
    setPending(true);
    setState(null);
    try {
      await save();
      setState({ tone: "success", text: "Saved" });
      onSaved();
    } catch (failure) {
      if (failure instanceof ApiError && failure.code === "reason_required") {
        ask({
          title: `Change ${row.name}'s marks?`,
          explanation: "The marks are released to students. Give the reason for the change; it is kept in the activity log.",
          confirm: "Save marks",
          run: (reason) => save(reason),
        });
      } else setState({ tone: "error", text: errorMessage(failure) });
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={submit} className="mt-4 border-t border-line pt-4">
      {dialog}
      <div className="grid gap-3 sm:grid-cols-[repeat(auto-fill,minmax(150px,1fr))]">
        {sheet.criteria.map((criterion) => (
          <label key={criterion.id} className="block text-sm">
            <span className="mb-1 block font-medium text-ink">
              {criterion.title} <span className="text-muted">/ {Number(criterion.max_marks)}</span>
            </span>
            <Input
              type="number"
              inputMode="decimal"
              min={0}
              max={Number(criterion.max_marks)}
              step="0.5"
              value={values[criterion.id] ?? ""}
              onChange={(change) => setValues((current) => ({ ...current, [criterion.id]: change.target.value }))}
            />
          </label>
        ))}
      </div>
      <label className="mt-3 block text-sm">
        <span className="mb-1 block font-medium text-ink">Remark for the student</span>
        <Textarea rows={2} maxLength={2000} value={remark} onChange={(change) => setRemark(change.target.value)} placeholder="What went well, what to improve." />
      </label>
      <div className="mt-3 flex items-center gap-3">
        <Button type="submit" size="sm" pending={pending}>
          Save marks
        </Button>
        {state && (
          <span role="status" className={`inline-flex items-center gap-1 text-sm ${state.tone === "success" ? "text-emerald-700" : "text-critical"}`}>
            {state.tone === "success" && <Check aria-hidden="true" className="size-4" />}
            {state.text}
          </span>
        )}
      </div>
    </form>
  );
}

/** Every student's scores and total, for the event's managers. */
function MarksTable({ event, sheet }: { event: EventDetail; sheet: EventRoster }) {
  return (
    <div className="mt-8">
      <h3 className="mb-3 font-display text-base font-bold text-navy-900">Scores (average of the assessors)</h3>
      <TableFrame label="Scores per student">
          <thead>
            <tr>
              <th className={thClass}>Student</th>
              {sheet.criteria.map((criterion) => (
                <th key={criterion.id} className={thClass}>
                  {criterion.title} / {Number(criterion.max_marks)}
                </th>
              ))}
              <th className={thClass}>Total / {Number(event.max_marks)}</th>
            </tr>
          </thead>
          <tbody>
            {sheet.students.map((row) => (
              <tr key={row.id}>
                <td className={tdClass}>
                  <span className="font-semibold text-ink">{row.name}</span>
                  <span className="block text-xs text-muted">{row.roll_no}</span>
                </td>
                {sheet.criteria.map((criterion) => (
                  <td key={criterion.id} className={tdClass}>
                    {row.scores?.[criterion.id] ? Number(row.scores[criterion.id]) : "–"}
                  </td>
                ))}
                <td className={`${tdClass} font-semibold`}>{row.state === "complete" ? Number(row.total) : row.state ? STATE_WORDS[row.state] : "–"}</td>
              </tr>
            ))}
          </tbody>
      </TableFrame>
    </div>
  );
}

function details(event: EventDetail, extra: string[]): string[] {
  return [`${eventWhen(event)} · ${eventPlace(event) ?? (event.link ? "Online" : "Place to be announced")}`, `For: ${eventAudience(event)}`, ...extra];
}

function attendancePdf(event: EventDetail, sheet: EventRoster) {
  return downloadTablePdf({
    title: `Attendance: ${event.title}`,
    details: details(event, [
      `Present ${sheet.attendance.present} · Absent ${sheet.attendance.absent} · On leave ${sheet.attendance.leave ?? 0} · Not marked ${sheet.attendance.unmarked} · Total ${sheet.students.length}`,
      ...(sheet.assessors.length ? [`Taken by: ${sheet.assessors.map((a) => a.name).join(", ")}`] : []),
    ]),
    head: ["#", "Roll no.", "Name", "Department", "Team", "Attendance", "Marked by"],
    body: sheet.students.map((row, index) => [
      index + 1,
      row.roll_no ?? "",
      row.name,
      row.department ?? "",
      row.team ?? "",
      row.attendance ? ATTENDANCE_WORDS[row.attendance] : "Not marked",
      row.attendance_by ?? "",
    ]),
    fileName: pdfName(event.title, "attendance"),
    signature: "Signature of the assessor",
  });
}

function marksPdf(event: EventDetail, sheet: EventRoster) {
  const all = sheet.sees_all_marks;
  return downloadTablePdf({
    title: `${all ? "Marks" : "My marks"}: ${event.title}`,
    details: details(event, [
      `Out of ${Number(event.max_marks)}${all ? ` · each criterion is the average of ${sheet.assessors.length} assessor${sheet.assessors.length === 1 ? "" : "s"}` : ""}`,
      event.marks_released_at ? `Released to students ${formatDateTime(event.marks_released_at)}` : "Not released to students yet",
    ]),
    head: ["#", "Roll no.", "Name", "Team", ...sheet.criteria.map((c) => `${c.title} (${Number(c.max_marks)})`), `Total (${Number(event.max_marks)})`],
    body: sheet.students.map((row, index) => {
      const cells = sheet.criteria.map((c) => {
        const value = all ? row.scores?.[c.id] : row.my_marks?.[c.id];
        return row.attendance === "absent" || row.attendance === "leave" ? ATTENDANCE_WORDS[row.attendance] : value ? String(Number(value)) : "–";
      });
      let total: string;
      if (row.attendance === "absent" || row.attendance === "leave") total = ATTENDANCE_WORDS[row.attendance];
      else if (all) total = row.state === "complete" && row.total ? String(Number(row.total)) : "Not marked yet";
      else {
        const own = sheet.criteria.map((c) => row.my_marks?.[c.id]);
        total = own.every((value) => value !== undefined) ? String(own.reduce((sum, value) => sum + Number(value), 0)) : "Not marked yet";
      }
      return [index + 1, row.roll_no ?? "", row.name, row.team ?? "", ...cells, total];
    }),
    fileName: pdfName(event.title, all ? "marks" : "my-marks"),
    landscape: sheet.criteria.length > 3,
    signature: all ? "Signature of the coordinator" : "Signature of the assessor",
  });
}
