"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronLeft, ChevronRight, Minus, Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { MarkingInstructions } from "@/components/MarkingInstructions";
import { SignedIn } from "@/components/SignedIn";
import { useReason } from "@/components/useReason";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, Pill } from "@/components/ui/Page";
import { ApiError, api, errorMessage } from "@/lib/api/client";
import type { MarkingSheet, RubricCriterion } from "@/lib/api/types";
import { formatDateTime, groupName } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/**
 * Scoring a team (ui-ux §5.3; Phase 4 step 4), on a phone or tablet: attendance, a mark per student per criterion
 * (saved as it is typed), "apply to all members", band hints, a remark for the team, Submit team. Submit checks the sheet
 * first and pops up what is left to do, each with a button that goes to it; a submitted sheet pops up a confirmation with
 * each student's total and the next team to mark.
 */
const ATTENDANCE_LABEL = {
  present: "Present",
  absent: "Absent",
  leave: "Leave",
} as const;
const ATTENDANCE_ON = {
  present: "bg-emerald-700 text-white",
  absent: "bg-red-600 text-white",
  leave: "bg-amber-500 text-navy-900",
} as const;
const SUBMIT_CHECKS = ["incomplete", "remark_required", "demo"];

export default function ScorePage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <Score />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function Score() {
  const params = useSearchParams();
  const phase = params.get("phase") ?? "";
  const team = params.get("team") ?? "";
  const sheet = useQuery(phase && team ? `sheet-${phase}-${team}` : null, () => api.sheet(phase, team));
  if (!phase || !team) return <Notice tone="error">Choose a team from Marking.</Notice>;
  if (sheet.error) return <Notice tone="error">{sheet.error}</Notice>;
  // Going to the next team keeps the last team's sheet until the new one arrives: never show one team's marks under another.
  if (!sheet.data || sheet.data.team.id !== team || sheet.data.phase.id !== phase) return <Loading />;
  return <Sheet key={`${phase}-${team}`} sheet={sheet.data} reload={sheet.reload} onChange={sheet.setData} />;
}

type Cell = {
  value: string;
  version: number | null;
  saving: boolean;
  error: string | null;
};
const key = (criterion: string, student: string) => `${criterion}:${student}`;

/** Something stopping Submit, and the element on the page where it is fixed. */
type Problem = { text: string; target: string | null; unsaved?: boolean };
type NextTeam = { href: string; name: string };
type Popup =
  | { kind: "problems"; problems: Problem[]; note: string | null }
  | { kind: "error"; title: string; text: string; retry: boolean }
  | { kind: "done"; at: string; next: NextTeam | null };
type RemarkState = { saving: boolean; saved: boolean; error: string | null };

/** "Asha", "Asha and Ravi", "Asha, Ravi and Meena". */
function names(list: { name: string }[]): string {
  const all = list.map((s) => s.name);
  return all.length < 2 ? (all[0] ?? "") : `${all.slice(0, -1).join(", ")} and ${all[all.length - 1]}`;
}

function Sheet({ sheet, reload, onChange }: { sheet: MarkingSheet; reload: () => void; onChange: (sheet: MarkingSheet) => void }) {
  const [cells, setCells] = useState<Record<string, Cell>>(() =>
    Object.fromEntries(
      sheet.marks.map((m) => [
        key(m.criterion_id, m.student_id),
        {
          value: String(Number(m.value)),
          version: m.version,
          saving: false,
          error: null,
        },
      ]),
    ),
  );
  // The same cells, current at every moment: Submit reads them after waiting for the last saves, when this render's copy is old.
  const cellsNow = useRef(cells);
  const [remarks, setRemarks] = useState<Record<string, string>>(() =>
    Object.fromEntries(sheet.remarks.filter((r) => !r.student_id).map((r) => [r.component_id, r.remark])),
  );
  const savedRemarks = useRef<Record<string, string>>({ ...remarks });
  const [remarkState, setRemarkState] = useState<Record<string, RemarkState>>({});
  const [demo, setDemo] = useState<boolean | null>(sheet.demo_shown);
  const [popup, setPopup] = useState<Popup | null>(null);
  // After a Submit that found something missing, the missing parts are outlined in red until they are filled in.
  const [tried, setTried] = useState(false);
  const [pending, setPending] = useState(false);
  const submitted = Boolean(sheet.submitted_at);
  const open = sheet.phase.state === "open";
  const { ask, dialog } = useReason(reload);
  const present = sheet.students.filter((s) => s.attendance !== "absent" && s.attendance !== "leave");
  // Saves still on their way: Submit waits for them, so a mark typed just before tapping Submit is never lost.
  const inflight = useRef(new Set<Promise<void>>());
  // The reader's own parts; a part marked only for absent students (as their guide) is not needed to submit.
  const ownComponents = sheet.components.filter((c) => !c.absent_only);
  const criteria = ownComponents.flatMap((c) => c.criteria);
  const away = (s: { attendance: string }) => s.attendance === "absent" || s.attendance === "leave";
  const absentees = sheet.students.filter(away);
  const isMarked = (now: Record<string, Cell>, criterionId: string, studentId: string) => {
    const cell = now[key(criterionId, studentId)];
    return Boolean(cell && cell.value.trim() !== "" && !cell.error && !cell.saving);
  };
  const needed = criteria.length * present.length;
  const entered = criteria.reduce((n, c) => n + present.filter((s) => isMarked(cells, c.id, s.id)).length, 0);
  const failed = criteria.flatMap((c) => present.filter((s) => cells[key(c.id, s.id)]?.error).map((s) => `m-${c.id}-${s.id}`));
  const unmarked = sheet.students.filter((s) => s.attendance === "unmarked").length;

  // The latest saved version of each cell, and each cell's saves in order: two quick taps (4 then 5) never race.
  const versions = useRef<Record<string, number | null>>(Object.fromEntries(sheet.marks.map((m) => [key(m.criterion_id, m.student_id), m.version])));
  const queues = useRef<Record<string, Promise<void>>>({});

  function patch(k: string, change: (cell: Cell) => Cell) {
    cellsNow.current = {
      ...cellsNow.current,
      [k]: change(
        cellsNow.current[k] ?? {
          value: "",
          version: null,
          saving: false,
          error: null,
        },
      ),
    };
    setCells(cellsNow.current);
  }

  function save(criterion: RubricCriterion, studentId: string, raw: string, reason?: string): Promise<void> {
    const k = key(criterion.id, studentId);
    const saving = (queues.current[k] ?? Promise.resolve()).then(() => saveNow(criterion, studentId, raw, reason));
    queues.current[k] = saving;
    inflight.current.add(saving);
    void saving.finally(() => inflight.current.delete(saving));
    return saving;
  }

  async function saveNow(criterion: RubricCriterion, studentId: string, raw: string, reason?: string) {
    const k = key(criterion.id, studentId);
    const value = raw.trim() === "" ? null : raw.trim();
    patch(k, (c) => ({ ...c, value: raw, saving: true, error: null }));
    try {
      const saved = await api.putMark({
        phase_id: sheet.phase.id,
        team_id: sheet.team.id,
        criterion_id: criterion.id,
        student_id: studentId,
        value,
        version: versions.current[k] ?? null,
        reason: reason ?? null,
      });
      versions.current[k] = saved.version;
      patch(k, () => ({
        value: saved.value === null ? "" : String(Number(saved.value)),
        version: saved.version,
        saving: false,
        error: null,
      }));
    } catch (failure) {
      if (failure instanceof ApiError && failure.code === "reason_required") {
        patch(k, (c) => ({ ...c, saving: false }));
        ask({
          title: "Why are you changing this mark?",
          explanation: `${failure.message.replace(/ Give a reason.*$/, "")} The old and new marks and your reason are kept.`,
          confirm: "Save the change",
          run: async (why) => {
            await save(criterion, studentId, raw, why);
          },
        });
        return;
      }
      patch(k, (c) => ({ ...c, saving: false, error: errorMessage(failure) }));
    }
  }

  /** Saves the team remark when it changed (on leaving the box, and before Submit). Throws when it did not save. */
  async function saveRemark(componentId: string) {
    const text = (remarks[componentId] ?? "").trim();
    if (!text || text === (savedRemarks.current[componentId] ?? "").trim()) return;
    setRemarkState((r) => ({
      ...r,
      [componentId]: { saving: true, saved: false, error: null },
    }));
    try {
      await api.putRemark({
        phase_id: sheet.phase.id,
        team_id: sheet.team.id,
        component_id: componentId,
        remark: text,
      });
      savedRemarks.current[componentId] = text;
      setRemarkState((r) => ({
        ...r,
        [componentId]: { saving: false, saved: true, error: null },
      }));
    } catch (failure) {
      setRemarkState((r) => ({
        ...r,
        [componentId]: {
          saving: false,
          saved: false,
          error: errorMessage(failure),
        },
      }));
      throw failure;
    }
  }

  async function attendance(studentIds: string[], status: string) {
    try {
      for (const studentId of studentIds)
        await api.putAttendance({
          phase_id: sheet.phase.id,
          team_id: sheet.team.id,
          student_id: studentId,
          status,
        });
      reload();
    } catch (failure) {
      reload();
      setPopup({
        kind: "error",
        title: "Attendance was not saved",
        text: errorMessage(failure),
        retry: false,
      });
    }
  }

  /** What still stops Submit, in page order, each with the place to fix it. */
  function findProblems(now: Record<string, Cell>): Problem[] {
    const list: Problem[] = [];
    for (const component of ownComponents) {
      for (const c of component.criteria) {
        for (const s of present) {
          const cell = now[key(c.id, s.id)];
          if (cell?.error)
            list.push({
              text: `${s.name}, ${c.title}: the mark did not save. ${cell.error}`,
              target: `m-${c.id}-${s.id}`,
              unsaved: true,
            });
        }
        const missing = present.filter((s) => !now[key(c.id, s.id)]?.error && !isMarked(now, c.id, s.id));
        if (missing.length)
          list.push({
            text: `${c.title}: no mark yet for ${names(missing)}.`,
            target: `m-${c.id}-${missing[0].id}`,
          });
      }
      // A team remark is about the students who presented: with the whole team absent, none is needed.
      if (present.length > 0 && !(remarks[component.id] ?? "").trim())
        list.push({
          text: sheet.components.length > 1 ? `Write the remark for the team under ${component.name}.` : "Write the remark for the team.",
          target: `remark-${component.id}`,
        });
    }
    if (sheet.team.programme === "mini" && demo === null)
      list.push({
        text: "Say whether the team showed a working demonstration.",
        target: "demo",
      });
    return list;
  }

  /** A note under the list when a student with no marks may simply not have presented. */
  function attendanceNote(now: Record<string, Cell>): string | null {
    const gaps = present.filter((s) => s.attendance === "unmarked" && criteria.some((c) => !isMarked(now, c.id, s.id)));
    if (!gaps.length) return null;
    return sheet.can_attendance
      ? `If ${names(gaps)} did not present, mark them Absent or Leave under Who is here; they then need no marks.`
      : `If ${names(gaps)} did not present, the panel marks them Absent or Leave; then they need no marks from you.`;
  }

  /** The next team this person has to mark: the rest of the same panel in slot order, then their teams as guide. */
  async function nextTeam(): Promise<NextTeam | null> {
    const [panels, guiding] = await Promise.allSettled([api.judgePanels(), api.guideTeams()]);
    if (panels.status === "fulfilled") {
      for (const panel of panels.value) {
        const at = panel.teams.findIndex((t) => t.team_id === sheet.team.id);
        if (panel.phase_id !== sheet.phase.id || at < 0) continue;
        const next = [...panel.teams.slice(at + 1), ...panel.teams.slice(0, at)].find((t) => !t.submitted);
        if (next)
          return {
            href: `/staff/score/?phase=${panel.phase_id}&team=${next.team_id}`,
            name: groupName(next.code),
          };
      }
    }
    if (guiding.status === "fulfilled") {
      const next = guiding.value.find(
        (t) => !t.submitted && !t.given_for_you?.length && !(t.team_id === sheet.team.id && t.phase_id === sheet.phase.id),
      );
      if (next)
        return {
          href: `/staff/score/?phase=${next.phase_id}&team=${next.team_id}`,
          name: groupName(next.code),
        };
    }
    return null;
  }

  async function submit() {
    setPending(true);
    setPopup(null);
    try {
      // A mark still in its box is saved when the box loses focus; then wait for every save to finish.
      if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
      await Promise.allSettled([...inflight.current]);
      for (const component of sheet.components) await saveRemark(component.id);
      const problems = findProblems(cellsNow.current);
      if (problems.length) {
        setTried(true);
        setPopup({
          kind: "problems",
          problems,
          note: attendanceNote(cellsNow.current),
        });
        return;
      }
      const saved = await api.submitSheet(sheet.phase.id, sheet.team.id, sheet.team.programme === "mini" ? demo : null);
      onChange(saved);
      setTried(false);
      setPopup({
        kind: "done",
        at: saved.submitted_at ?? new Date().toISOString(),
        next: await nextTeam(),
      });
    } catch (failure) {
      if (failure instanceof ApiError && SUBMIT_CHECKS.includes(failure.code ?? "")) {
        // The server found a gap this page did not (another device, or a mark that did not save): show its words.
        const problems = findProblems(cellsNow.current);
        setTried(true);
        setPopup({
          kind: "problems",
          problems: problems.length ? problems : [{ text: failure.message, target: null }],
          note: attendanceNote(cellsNow.current),
        });
      } else if (failure instanceof ApiError && failure.status === 409) {
        reload();
        setPopup({
          kind: "error",
          title: "This team is already submitted",
          text: `${failure.message} Your marks are saved. A change now asks for a reason.`,
          retry: false,
        });
      } else {
        setPopup({
          kind: "error",
          title: "Your marks were not submitted",
          text: errorMessage(failure),
          retry: true,
        });
      }
    } finally {
      setPending(false);
    }
  }

  /** Close the pop-up, then scroll to the place to fix and put the cursor there. */
  function goTo(target: string | null) {
    setPopup(null);
    if (!target) return;
    // After the pop-up has closed (closing hands focus back to the Submit button).
    window.setTimeout(() => {
      const element = document.getElementById(target);
      if (!element) return;
      // Show the whole criterion (or the remark with its label) from its title, just below the sticky header and banner.
      const section = element.closest("fieldset") ?? element.parentElement ?? element;
      const covered = Math.max(
        0,
        ...Array.from(document.querySelectorAll<HTMLElement>("header, [role=status]"))
          .filter((e) => getComputedStyle(e).position === "sticky" && e.getBoundingClientRect().top < 200)
          .map((e) => e.getBoundingClientRect().bottom),
      );
      window.scrollTo({
        top: section.getBoundingClientRect().top + window.scrollY - covered - 12,
        behavior: "smooth",
      });
      const focusable = element.matches("input, textarea, button")
        ? element
        : element.querySelector<HTMLElement>("input:not(:disabled), textarea:not(:disabled)");
      focusable?.focus({ preventScroll: true });
    }, 80);
  }

  const missingFor = (criterion: RubricCriterion) => present.filter((s) => !isMarked(cells, criterion.id, s.id));

  return (
    <>
      <Link href="/staff/judge/" className="mb-4 inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:underline">
        <ChevronLeft aria-hidden="true" className="size-4" /> Your marking
      </Link>
      <PageHeader
        eyebrow={`${sheet.phase.name} · ${sheet.team.code}`}
        title={groupName(sheet.team.code)}
        description={
          <span className="flex flex-wrap items-center gap-2">
            {sheet.team.title && <span className="basis-full text-base font-semibold text-ink">{sheet.team.title}</span>}
            <Pill tone={open ? "green" : "slate"}>{open ? "Marking open" : `Phase ${sheet.phase.state}`}</Pill>
            {submitted && <Pill tone="navy">{`Submitted ${formatDateTime(sheet.submitted_at as string)}`}</Pill>}
            {open && sheet.marks_until && <Pill tone="orange">{`Mark until ${formatDateTime(sheet.marks_until)}`}</Pill>}
          </span>
        }
      />
      <div className="space-y-6">
        {submitted && (
          <Notice tone="success" title={`You submitted this team on ${formatDateTime(sheet.submitted_at as string)}`}>
            Your marks are saved. You can still change a mark: the portal asks for a reason, which is kept in the activity log.
          </Notice>
        )}
        {!submitted && sheet.given_for_you && sheet.given_for_you.length > 0 && (
          <Notice tone="success" title="Nothing left for you to do here">
            {sheet.given_for_you.join(", ")} gave every mark of your guide&apos;s part for this team in your place, so you do not need to submit
            this sheet. If a mark should be different, tell them.
          </Notice>
        )}
        <MarkingAs sheet={sheet} absentees={absentees.length} />
        {open && <MarkingInstructions everyone={sheet.phase.marking_note} panel={sheet.panel_note} />}
        {sheet.marks_absent && !sheet.you_guide && (
          <Notice tone="info" title="You are marking as super admin">
            Your mark counts where nobody else&apos;s does yet: for a student who was absent or on the guide&apos;s part when the guide has
            not marked, and on a judges&apos; part in place of the judges who have not marked. Where a mark is already given, saving
            changes it and asks for a reason.
          </Notice>
        )}
        {sheet.can_attendance && open && (
          <Panel
            title="Who is here"
            id="attendance"
            description="Students who are absent or on leave get no marks and show as such, never as zero. Tap again to undo."
            actions={
              unmarked > 0 ? (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    void attendance(
                      sheet.students.filter((s) => s.attendance === "unmarked").map((s) => s.id),
                      "present",
                    )
                  }
                >
                  Everyone else present
                </Button>
              ) : undefined
            }
          >
            <ul className="divide-y divide-line">
              {sheet.students.map((student) => (
                <li key={student.id} className="flex flex-wrap items-center justify-between gap-3 py-2">
                  <span className="min-w-0 font-semibold text-ink">
                    {student.name} <span className="font-normal text-muted">{student.roll_no}</span>
                    {student.attendance === "unmarked" && <span className="ml-2 whitespace-nowrap text-xs font-semibold text-orange-700">Not marked</span>}
                  </span>
                  <span role="group" aria-label={`${student.name}: attendance`} className="flex gap-1">
                    {(["present", "absent", "leave"] as const).map((status) => (
                      <button
                        key={status}
                        type="button"
                        aria-pressed={student.attendance === status}
                        onClick={() => void attendance([student.id], student.attendance === status ? "unmarked" : status)}
                        className={`min-h-11 rounded-full px-4 text-sm font-semibold ${student.attendance === status ? ATTENDANCE_ON[status] : "bg-white text-navy-900 ring-1 ring-line"}`}
                      >
                        {ATTENDANCE_LABEL[status]}
                      </button>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          </Panel>
        )}
        {sheet.components.map((component) => {
          // A part this reader marks only for absent students, when nobody was absent: nothing to show.
          if (component.absent_only && absentees.length === 0) return null;
          const remarkMissing = tried && !component.absent_only && !(remarks[component.id] ?? "").trim();
          const remark = remarkState[component.id];
          return (
            <Panel
              key={component.id}
              title={`${component.name} · ${Number(component.max_marks)} marks`}
              id={`component-${component.id}`}
              actions={
                component.absent_only ? (
                  <Pill tone="amber">Absent students only · as guide</Pill>
                ) : component.assessor_kind === "supervisor" ? (
                  <Pill tone="sky">Guide&apos;s part</Pill>
                ) : (
                  <Pill tone="navy">Judges&apos; part</Pill>
                )
              }
            >
              <div className="space-y-5">
                {component.absent_only && (
                  <p className="rounded-2xl bg-amber-50 p-3 text-sm text-amber-900 ring-1 ring-amber-100">
                    As the team&apos;s guide, you give these marks for the students who were absent or on leave. The judges mark the others.
                  </p>
                )}
                {component.criteria.map((criterion) => {
                  const missing = open && tried && !component.absent_only ? missingFor(criterion) : [];
                  return (
                    <fieldset
                      key={criterion.id}
                      id={`criterion-${criterion.id}`}
                      className={`rounded-2xl p-4 transition ${missing.length ? "bg-red-50/70 ring-2 ring-critical/50" : "bg-surface"}`}
                    >
                      <legend className="sr-only">{criterion.title}</legend>
                      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 font-semibold text-navy-900">
                        <span>
                          {criterion.title} <span className="font-normal text-muted">out of {Number(criterion.max_marks)}</span>
                        </span>
                        {advisedLabel(criterion) && (
                          <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-semibold text-brand-700 ring-1 ring-brand-100">
                            {advisedLabel(criterion)}
                          </span>
                        )}
                      </p>
                      {criterion.bands.length > 0 && (
                        <p className="mt-1 text-xs text-muted">
                          {criterion.bands.map((b) => `${b.level[0].toUpperCase() + b.level.slice(1)} ${Number(b.min)}–${Number(b.max)}`).join(" · ")}
                        </p>
                      )}
                      {missing.length > 0 && (
                        <p className="mt-2 flex items-center gap-1.5 text-sm font-semibold text-critical">
                          <AlertTriangle aria-hidden="true" className="size-4 shrink-0" /> No mark yet for {names(missing)}
                        </p>
                      )}
                      {present.length > 1 && open && !component.absent_only && (
                        <div className="mt-3 rounded-2xl bg-brand-50 p-3 ring-1 ring-brand-100">
                          <p className="mb-2 text-sm font-semibold text-navy-900">
                            Whole team <span className="font-normal text-muted">· one tap gives every present student this mark; change anyone below</span>
                          </p>
                          <Scale
                            max={Number(criterion.max_marks)}
                            label={`${criterion.title}: whole team`}
                            selected={sameFor(present.map((s) => cells[key(criterion.id, s.id)]?.value ?? ""))}
                            tone="brand"
                            advised={criterion}
                            onPick={(value) => present.forEach((s) => void save(criterion, s.id, value))}
                          />
                        </div>
                      )}
                      <div className="mt-3 grid gap-4 lg:grid-cols-2">
                        {sheet.students.map((student) => {
                          const cell = cells[key(criterion.id, student.id)];
                          const id = `m-${criterion.id}-${student.id}`;
                          // Present students are the judges' in a part marked here only for absent students.
                          if (component.absent_only && !away(student)) return null;
                          const judged = sheet.filled?.find((f) => f.criterion_id === criterion.id && f.student_id === student.id);
                          if (judged)
                            return (
                              <p key={student.id} className="text-sm text-muted">
                                <span className="font-semibold text-ink">{student.name}</span>: every judge has marked (
                                {judged.marks.map((m) => `${m.by} ${Number(m.value)}`).join(", ")}).{" "}
                                <Link className="font-semibold text-navy-900 underline" href={`/staff/assessment/marks/?phase=${sheet.phase.id}&team=${sheet.team.id}`}>
                                  Change a judge&apos;s mark
                                </Link>
                              </p>
                            );
                          if (away(student) && !sheet.marks_absent)
                            return (
                              <p key={student.id} className="text-sm text-muted">
                                {student.name}: {student.attendance === "leave" ? "on leave" : "absent"}, marked by their guide
                              </p>
                            );
                          const empty = missing.some((s) => s.id === student.id);
                          return (
                            <div key={student.id}>
                              <div className="mb-1.5 flex items-center justify-between gap-3">
                                <label htmlFor={id} className="min-w-0 truncate text-sm font-semibold text-ink">
                                  {student.name}
                                  {away(student) && (
                                    <span className="ml-2 text-xs font-semibold text-amber-800">{student.attendance === "leave" ? "On leave" : "Absent"} · you mark as {sheet.you_guide ? "guide" : "super admin"}</span>
                                  )}
                                </label>
                                <TypedMark
                                  id={id}
                                  key={`${cell?.version ?? "new"}-${cell?.value ?? ""}`}
                                  value={cell?.value ?? ""}
                                  disabled={!open}
                                  invalid={Boolean(cell?.error) || empty}
                                  describedBy={`${id}-state`}
                                  onSave={(raw) => void save(criterion, student.id, raw)}
                                />
                              </div>
                              <Scale
                                max={Number(criterion.max_marks)}
                                label={`${criterion.title}: ${student.name}`}
                                selected={cell?.value ?? ""}
                                disabled={!open}
                                advised={criterion}
                                onPick={(value) => void save(criterion, student.id, value)}
                              />
                              <p
                                id={`${id}-state`}
                                className={`mt-1 flex min-h-4 items-start gap-1 text-xs ${cell?.error ? "font-semibold text-critical" : "text-muted"}`}
                                aria-live="polite"
                              >
                                {cell?.error && <AlertTriangle aria-hidden="true" className="mt-px size-3.5 shrink-0" />}
                                {cell?.saving ? (
                                  "Saving…"
                                ) : cell?.error ? (
                                  `Not saved: ${cell.error} Tap a mark or type it again.`
                                ) : cell?.value ? (
                                  <span className="inline-flex items-center gap-1 text-emerald-700">
                                    <CheckCircle2 aria-hidden="true" className="size-3.5" /> Saved
                                  </span>
                                ) : (
                                  ""
                                )}
                                {!cell?.saving && !cell?.error && outsideAdvice(criterion, cell?.value ?? "") && (
                                  <span className="font-semibold text-orange-700">{` · outside the ${advisedLabel(criterion)?.toLowerCase()}; say why in the remark`}</span>
                                )}
                              </p>
                            </div>
                          );
                        })}
                      </div>
                    </fieldset>
                  );
                })}
                {!component.absent_only && (
                <>
                <Field
                  id={`remark-${component.id}`}
                  label="Remark for the team"
                  hint="Required before you submit. Students read it once results are published. It is saved when you leave the box."
                >
                  <Textarea
                    id={`remark-${component.id}`}
                    className={`min-h-20 ${remarkMissing ? "border-critical ring-4 ring-critical/10" : ""}`}
                    disabled={!open}
                    value={remarks[component.id] ?? ""}
                    onChange={(event) =>
                      setRemarks((r) => ({
                        ...r,
                        [component.id]: event.target.value,
                      }))
                    }
                    onBlur={() => void saveRemark(component.id).catch(() => undefined)}
                    aria-invalid={remarkMissing || undefined}
                    aria-describedby={`remark-${component.id}-hint remark-${component.id}-state`}
                  />
                </Field>
                <p
                  id={`remark-${component.id}-state`}
                  aria-live="polite"
                  className={`-mt-3 flex min-h-4 items-center gap-1 text-xs ${remark?.error || remarkMissing ? "font-semibold text-critical" : "text-muted"}`}
                >
                  {remarkMissing ? (
                    <>
                      <AlertTriangle aria-hidden="true" className="size-3.5" /> Write a remark for the team before you submit.
                    </>
                  ) : remark?.saving ? (
                    "Saving the remark…"
                  ) : remark?.error ? (
                    <>
                      <AlertTriangle aria-hidden="true" className="size-3.5" /> The remark did not save: {remark.error}
                    </>
                  ) : remark?.saved ? (
                    <span className="inline-flex items-center gap-1 text-emerald-700">
                      <CheckCircle2 aria-hidden="true" className="size-3.5" /> Remark saved
                    </span>
                  ) : null}
                </p>
                </>
                )}
              </div>
            </Panel>
          );
        })}
        {sheet.team.programme === "mini" && open && (
          <fieldset id="demo" className={`rounded-3xl bg-white p-5 ring-1 ${tried && demo === null ? "ring-2 ring-critical/50" : "ring-line"}`}>
            <legend className="font-semibold text-navy-900">Did the team show a working demonstration?</legend>
            <div className="mt-2 flex gap-4">
              {[
                [true, "Yes"],
                [false, "No (say why in the remark)"],
              ].map(([value, label]) => (
                <label key={String(value)} className="flex min-h-11 items-center gap-2 text-sm">
                  <input type="radio" name="demo" className="size-5 accent-brand-600" checked={demo === value} onChange={() => setDemo(value as boolean)} />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        {open && !submitted && (
          <div className="sticky bottom-0 z-10 rounded-3xl border border-line bg-surface/95 px-4 py-3 backdrop-blur [@media(max-height:500px)]:static">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0 flex-1 text-sm text-ink" aria-live="polite">
                <p>
                  <span className="font-semibold tabular">
                    {entered} of {needed}
                  </span>{" "}
                  marks entered
                  {needed > entered ? (
                    <span className="text-muted">{` · ${needed - entered} to go`}</span>
                  ) : (
                    <span className="font-semibold text-emerald-700"> · ready to submit</span>
                  )}
                  {unmarked > 0 && sheet.can_attendance && <span className="text-orange-700">{` · attendance not marked for ${unmarked}`}</span>}
                </p>
                {failed.length > 0 && (
                  <button
                    type="button"
                    onClick={() => goTo(failed[0])}
                    className="mt-0.5 inline-flex items-center gap-1 text-left text-sm font-semibold text-critical underline-offset-2 hover:underline"
                  >
                    <AlertTriangle aria-hidden="true" className="size-4 shrink-0" />
                    {failed.length === 1 ? "1 mark did not save. Show it" : `${failed.length} marks did not save. Show the first`}
                  </button>
                )}
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-line" aria-hidden="true">
                  <div
                    className={`h-full rounded-full transition-all ${needed > 0 && entered >= needed ? "bg-emerald-600" : "bg-brand-500"}`}
                    style={{
                      width: `${needed ? Math.round((entered / needed) * 100) : 100}%`,
                    }}
                  />
                </div>
              </div>
              <Button size="lg" className="shrink-0" pending={pending} onClick={() => void submit()}>
                {pending ? "Submitting…" : "Submit team"}
              </Button>
            </div>
          </div>
        )}
        {submitted && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-3xl bg-emerald-50 px-5 py-4 ring-1 ring-emerald-100">
            <p className="flex items-center gap-2 text-sm font-semibold text-emerald-900">
              <CheckCircle2 aria-hidden="true" className="size-5 shrink-0" /> Submitted {formatDateTime(sheet.submitted_at as string)}. Your marks are saved.
            </p>
            <ButtonLink href="/staff/judge/" variant="secondary" size="sm">
              Back to your marking
            </ButtonLink>
          </div>
        )}
      </div>
      {dialog}
      {popup?.kind === "problems" && (
        <Dialog
          open
          tone="error"
          title={popup.problems.length === 1 ? "One thing to finish before you submit" : `${popup.problems.length} things to finish before you submit`}
          onClose={() => setPopup(null)}
          actions={
            <>
              <Button variant="ghost" onClick={() => setPopup(null)}>
                Close
              </Button>
              <Button onClick={() => goTo(popup.problems.find((p) => p.target)?.target ?? null)}>Take me there</Button>
            </>
          }
        >
          <p className="text-muted">
            {popup.problems.some((p) => p.unsaved)
              ? "The team is not submitted yet. Every other mark you entered is saved; enter the ones below again."
              : "Nothing is lost: every mark you entered is saved. The team is not submitted yet."}
          </p>
          <ul className="mt-4 space-y-2">
            {popup.problems.map((problem, i) => (
              <li key={i} className="flex items-start justify-between gap-3 rounded-2xl bg-red-50 p-3 ring-1 ring-red-100">
                <span className="flex min-w-0 items-start gap-2 text-red-900">
                  <AlertTriangle aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                  {problem.text}
                </span>
                {problem.target && (
                  <button
                    type="button"
                    onClick={() => goTo(problem.target)}
                    className="inline-flex shrink-0 items-center gap-0.5 text-sm font-semibold text-brand-600 hover:underline"
                  >
                    Fix <ChevronRight aria-hidden="true" className="size-4" />
                  </button>
                )}
              </li>
            ))}
          </ul>
          {popup.note && <p className="mt-4 rounded-2xl bg-amber-50 p-3 text-amber-900 ring-1 ring-amber-100">{popup.note}</p>}
        </Dialog>
      )}
      {popup?.kind === "error" && (
        <Dialog
          open
          tone="error"
          title={popup.title}
          onClose={() => setPopup(null)}
          actions={
            popup.retry ? (
              <>
                <Button variant="ghost" onClick={() => setPopup(null)}>
                  Close
                </Button>
                <Button onClick={() => void submit()}>Try again</Button>
              </>
            ) : (
              <Button onClick={() => setPopup(null)}>OK</Button>
            )
          }
        >
          <p>{popup.text}</p>
          {popup.retry && <p className="mt-3 text-muted">Every mark you entered is still saved. Check your connection, then try again.</p>}
        </Dialog>
      )}
      {popup?.kind === "done" && (
        <Dialog
          open
          tone="success"
          title="Marks submitted"
          onClose={() => setPopup(null)}
          actions={
            popup.next ? (
              <>
                <ButtonLink href="/staff/judge/" variant="ghost">
                  Back to your marking
                </ButtonLink>
                <ButtonLink href={popup.next.href} variant="primary">
                  Next: {popup.next.name} <ChevronRight aria-hidden="true" className="size-4" />
                </ButtonLink>
              </>
            ) : (
              <>
                <Button variant="ghost" onClick={() => setPopup(null)}>
                  Stay on this team
                </Button>
                <ButtonLink href="/staff/judge/" variant="primary">
                  Back to your marking
                </ButtonLink>
              </>
            )
          }
        >
          <p>
            <strong>{groupName(sheet.team.code)}</strong> · {sheet.phase.name}. Submitted {formatDateTime(popup.at)}.
          </p>
          <Totals sheet={sheet} cells={cells} />
          <p className="mt-4 text-muted">
            {popup.next ? "" : "You have no other team waiting to be marked. "}
            To change a mark later, open the team again; the portal asks for a reason.
          </p>
        </Dialog>
      )}
    </>
  );
}

/** Each student's total from this assessor, for the confirmation: what was just submitted, at a glance. */
/**
 * Which hat the reader wears on this team, in plain words at the top of the sheet (12 Dec 2026): the guide gives the
 * guide's part and every mark of an absent student; a judge gives the judges' part of the students who presented; a
 * judge who guides the team gives both, kept apart.
 */
function MarkingAs({ sheet, absentees }: { sheet: MarkingSheet; absentees: number }) {
  const guide = Boolean(sheet.you_guide);
  const judge = Boolean(sheet.you_judge);
  if (!guide && !judge) return null;
  const guideParts = sheet.components.filter((c) => c.assessor_kind === "supervisor" && !c.absent_only).map((c) => c.name);
  const judgeParts = sheet.components.filter((c) => c.assessor_kind !== "supervisor" && !c.absent_only).map((c) => c.name);
  const title = guide && judge ? "You mark this team as its guide and as a judge" : guide ? "You mark this team as its guide" : "You mark this team as a judge";
  return (
    <section aria-label="How you mark this team" className="rounded-3xl bg-navy-900 p-5 text-white">
      <p className="flex flex-wrap items-center gap-2 font-display text-lg font-bold">
        {guide && <span className="rounded-full bg-sky-400/20 px-3 py-0.5 text-sm text-sky-100 ring-1 ring-sky-300/40">Guide</span>}
        {judge && <span className="rounded-full bg-white/15 px-3 py-0.5 text-sm ring-1 ring-white/30">Judge</span>}
        {title}
      </p>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-white/85">
        {guide && guideParts.length > 0 && <li>As guide: give the {guideParts.join(" and ")} marks for every student who presented.</li>}
        {guide && (
          <li>
            As guide: give every mark of a student who was absent or on leave
            {absentees ? ` (${absentees} ${absentees === 1 ? "student" : "students"} here)` : " (nobody here was)"}. The judges do not mark them.
          </li>
        )}
        {judge && judgeParts.length > 0 && <li>As judge: give the {judgeParts.join(" and ")} marks for every student who presented.</li>}
        {guide && !judge && <li>The judges&apos; part of the students who presented is for the panel, not for you, so it is not on this sheet.</li>}
        {guide && judge && <li>Your judge marks and your guide marks are kept apart: each counts only in its own part.</li>}
      </ul>
    </section>
  );
}

function Totals({ sheet, cells }: { sheet: MarkingSheet; cells: Record<string, Cell> }) {
  // Present students: the reader's own parts. Absent students, for their guide: every part the guide gives them.
  const own = sheet.components.filter((c) => !c.absent_only).flatMap((c) => c.criteria);
  const every = sheet.components.flatMap((c) => c.criteria);
  return (
    <table className="mt-4 w-full text-sm">
      <thead>
        <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-muted">
          <th className="py-2 font-semibold">Student</th>
          <th className="py-2 text-right font-semibold">Your marks</th>
        </tr>
      </thead>
      <tbody>
        {sheet.students.map((s) => {
          const away = s.attendance === "absent" ? "Absent" : s.attendance === "leave" ? "On leave" : null;
          const criteria = away && sheet.marks_absent ? every : own;
          const max = criteria.reduce((sum, c) => sum + Number(c.max_marks), 0);
          const total = criteria.reduce((sum, c) => sum + Number(cells[key(c.id, s.id)]?.value || 0), 0);
          return (
            <tr key={s.id} className="border-b border-line last:border-0">
              <td className="py-2 font-medium text-ink">
                {s.name} <span className="text-xs text-muted">{s.roll_no}</span>
              </td>
              <td className="py-2 text-right font-semibold tabular text-navy-900">
                {away && !sheet.marks_absent ? (
                  <span className="font-normal text-muted">{away}</span>
                ) : (
                  <>
                    {Number(total.toFixed(2))} <span className="font-normal text-muted">/ {max}</span>
                  </>
                )}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** "Advised 2–5" (or "Advised at least 2" / "at most 5") from the department's advice, or null when there is none. */
function advisedLabel(criterion: RubricCriterion): string | null {
  const low = criterion.advised_min != null ? Number(criterion.advised_min) : null;
  const high = criterion.advised_max != null ? Number(criterion.advised_max) : null;
  if (low !== null && high !== null) return `Advised ${low}–${high}`;
  if (low !== null) return `Advised at least ${low}`;
  if (high !== null) return `Advised at most ${high}`;
  return null;
}

/** True when a given mark is outside the department's advice (advice only: the mark is saved either way). */
function outsideAdvice(criterion: RubricCriterion, raw: string): boolean {
  if (raw.trim() === "") return false;
  const value = Number(raw);
  return (criterion.advised_min != null && value < Number(criterion.advised_min)) || (criterion.advised_max != null && value > Number(criterion.advised_max));
}

/** "5" when every value is the same non-empty mark, otherwise "" (nothing highlighted on the whole-team row). */
function sameFor(values: string[]): string {
  const first = values[0] ?? "";
  return first !== "" && values.every((v) => Number(v) === Number(first)) ? first : "";
}

/**
 * Marks as buttons to tap (0 to the maximum) when the maximum is 10 or less; above that, − and + around the typed box.
 * A tap saves at once. Half marks (4.5) go in the small box beside the name.
 */
function Scale({
  max,
  label,
  selected,
  disabled,
  tone = "navy",
  advised,
  onPick,
}: {
  max: number;
  label: string;
  selected: string;
  disabled?: boolean;
  tone?: "navy" | "brand";
  /** The criterion, for its advised range: marks outside it are shown paler (still allowed). */
  advised?: RubricCriterion;
  onPick: (value: string) => void;
}) {
  const current = selected === "" ? null : Number(selected);
  if (max > 10) {
    const step = (by: number) => onPick(String(Math.min(max, Math.max(0, (current ?? 0) + by))));
    return (
      <div role="group" aria-label={label} className="flex items-center gap-2">
        <button type="button" disabled={disabled || current === 0} onClick={() => step(-1)} aria-label="One mark less" className={stepClass}>
          <Minus aria-hidden="true" className="size-5" />
        </button>
        <span className="min-w-16 text-center text-lg font-bold tabular text-navy-900">{current ?? "–"}</span>
        <button type="button" disabled={disabled || current === max} onClick={() => step(1)} aria-label="One mark more" className={stepClass}>
          <Plus aria-hidden="true" className="size-5" />
        </button>
      </div>
    );
  }
  const values = Array.from({ length: Math.floor(max) + 1 }, (_, i) => i);
  const on = tone === "brand" ? "bg-brand-600 text-white ring-brand-600" : "bg-navy-900 text-white ring-navy-900";
  return (
    <div role="group" aria-label={label} className={`grid gap-1.5 ${COLUMNS[values.length] ?? "grid-cols-6"} ${values.length > 7 ? "max-w-xl" : "max-w-md"}`}>
      {values.map((value) => (
        <button
          key={value}
          type="button"
          disabled={disabled}
          aria-pressed={current === value}
          onClick={() => {
            if (current !== value) onPick(String(value));
          }}
          className={`min-h-11 rounded-xl text-base font-bold tabular ring-1 transition disabled:opacity-50 ${
            current === value
              ? on
              : advised && outsideAdvice(advised, String(value))
                ? "border border-dashed border-muted/50 bg-surface text-muted ring-0 hover:border-navy-900/40"
                : "bg-white text-navy-900 ring-line hover:ring-navy-900/40"
          }`}
        >
          {value}
        </button>
      ))}
    </div>
  );
}

// Buttons per row by how many there are: up to 7 (0–6) on one row; 8 to 11 (0–10) on two rows on a phone, one on wider screens.
const COLUMNS: Record<number, string> = {
  1: "grid-cols-1",
  2: "grid-cols-2",
  3: "grid-cols-3",
  4: "grid-cols-4",
  5: "grid-cols-5",
  6: "grid-cols-6",
  7: "grid-cols-7",
  8: "grid-cols-4 sm:grid-cols-8",
  9: "grid-cols-5 sm:grid-cols-9",
  10: "grid-cols-5 sm:grid-cols-10",
  11: "grid-cols-6 sm:grid-cols-11",
};

const stepClass =
  "inline-flex size-11 items-center justify-center rounded-xl bg-white text-navy-900 ring-1 ring-line transition hover:ring-navy-900/40 disabled:opacity-40";

/** The typed mark, for half marks or a mark above 10: saved when the box loses focus. */
function TypedMark({
  id,
  value,
  disabled,
  invalid,
  describedBy,
  onSave,
}: {
  id: string;
  value: string;
  disabled: boolean;
  /** Outlined in red: the mark did not save, or Submit found it missing. */
  invalid: boolean;
  describedBy: string;
  onSave: (raw: string) => void;
}) {
  const [draft, setDraft] = useState(value);
  return (
    <input
      id={id}
      inputMode="decimal"
      disabled={disabled}
      value={draft}
      placeholder="–"
      onChange={(event) => setDraft(event.target.value)}
      onBlur={() => {
        if (draft.trim() !== value.trim()) onSave(draft);
      }}
      aria-describedby={describedBy}
      aria-invalid={invalid || undefined}
      className={`block min-h-11 w-20 shrink-0 rounded-xl border bg-white px-3 text-center text-lg font-semibold tabular focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-500/15 disabled:bg-surface ${invalid ? "border-critical ring-4 ring-critical/10" : "border-line"}`}
    />
  );
}
