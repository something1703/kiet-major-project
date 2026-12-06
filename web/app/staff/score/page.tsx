"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { Camera, ChevronLeft, Copy } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { useReason } from "@/components/useReason";
import { Button } from "@/components/ui/Button";
import { Field, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, Pill } from "@/components/ui/Page";
import { ApiError, api, errorMessage } from "@/lib/api/client";
import type { MarkingSheet, RubricCriterion } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/**
 * Scoring a team (ui-ux §5.3; Phase 4 step 4), on a phone or tablet: attendance, a mark per student per criterion
 * (saved as it is typed), "apply to all members", band hints, a remark for the team, the geocam photo, Submit team.
 */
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
  if (!phase || !team) return <Notice tone="error">Choose a team from your judge home.</Notice>;
  if (sheet.error) return <Notice tone="error">{sheet.error}</Notice>;
  if (!sheet.data) return <Loading />;
  return <Sheet sheet={sheet.data} reload={sheet.reload} onChange={sheet.setData} />;
}

type Cell = { value: string; version: number | null; saving: boolean; error: string | null };
const key = (criterion: string, student: string) => `${criterion}:${student}`;

function Sheet({ sheet, reload, onChange }: { sheet: MarkingSheet; reload: () => void; onChange: (sheet: MarkingSheet) => void }) {
  const [cells, setCells] = useState<Record<string, Cell>>(() =>
    Object.fromEntries(sheet.marks.map((m) => [key(m.criterion_id, m.student_id), { value: String(Number(m.value)), version: m.version, saving: false, error: null }])),
  );
  const [remarks, setRemarks] = useState<Record<string, string>>(() => Object.fromEntries(sheet.remarks.filter((r) => !r.student_id).map((r) => [r.component_id, r.remark])));
  const [demo, setDemo] = useState<boolean | null>(sheet.demo_shown);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const submitted = Boolean(sheet.submitted_at);
  const open = sheet.phase.state === "open";
  const { ask, dialog } = useReason(reload);
  const present = sheet.students.filter((s) => s.attendance !== "absent");

  async function save(criterion: RubricCriterion, studentId: string, raw: string, reason?: string) {
    const k = key(criterion.id, studentId);
    const value = raw.trim() === "" ? null : raw.trim();
    setCells((c) => ({ ...c, [k]: { ...(c[k] ?? { version: null }), value: raw, saving: true, error: null } }));
    try {
      const saved = await api.putMark({
        phase_id: sheet.phase.id,
        team_id: sheet.team.id,
        criterion_id: criterion.id,
        student_id: studentId,
        value,
        version: cells[k]?.version ?? null,
        reason: reason ?? null,
      });
      setCells((c) => ({ ...c, [k]: { value: saved.value === null ? "" : String(Number(saved.value)), version: saved.version, saving: false, error: null } }));
    } catch (failure) {
      if (failure instanceof ApiError && failure.code === "reason_required") {
        setCells((c) => ({ ...c, [k]: { ...c[k], saving: false } }));
        ask({
          title: "Why are you changing this mark?",
          explanation: "You submitted this team's sheet. The old and new marks and your reason are kept.",
          confirm: "Save the change",
          run: async (why) => {
            await save(criterion, studentId, raw, why);
          },
        });
        return;
      }
      setCells((c) => ({ ...c, [k]: { ...c[k], saving: false, error: errorMessage(failure) } }));
    }
  }

  async function attendance(studentId: string, status: string) {
    setError(null);
    try {
      await api.putAttendance({ phase_id: sheet.phase.id, team_id: sheet.team.id, student_id: studentId, status });
      reload();
    } catch (failure) {
      setError(errorMessage(failure));
    }
  }

  async function submit() {
    setPending(true);
    setError(null);
    try {
      for (const [componentId, text] of Object.entries(remarks)) {
        if (text.trim()) await api.putRemark({ phase_id: sheet.phase.id, team_id: sheet.team.id, component_id: componentId, remark: text.trim() });
      }
      onChange(await api.submitSheet(sheet.phase.id, sheet.team.id, sheet.team.programme === "mini" ? demo : null));
      setDone("Submitted. Later changes need a reason.");
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <Link href="/staff/judge/" className="mb-4 inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:underline">
        <ChevronLeft aria-hidden="true" className="size-4" /> Your panels
      </Link>
      <PageHeader
        eyebrow={`${sheet.team.code} · ${sheet.phase.name}`}
        title={sheet.team.title || sheet.team.code}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Pill tone={open ? "green" : "slate"}>{open ? "Marking open" : `Phase ${sheet.phase.state}`}</Pill>
            {submitted && <Pill tone="navy">{`Submitted ${formatDateTime(sheet.submitted_at as string)}`}</Pill>}
          </span>
        }
      />
      <div className="space-y-6">
        {done && <Notice tone="success">{done}</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
        {sheet.can_attendance && open && (
          <Panel title="Who is here" id="attendance" description="Absent students get no marks and show as absent, never as zero.">
            <ul className="space-y-2">
              {sheet.students.map((student) => (
                <li key={student.id} className="flex flex-wrap items-center justify-between gap-3">
                  <span className="font-semibold text-ink">
                    {student.name} <span className="font-normal text-muted">{student.roll_no}</span>
                  </span>
                  <span role="group" aria-label={`${student.name}: attendance`} className="flex gap-1">
                    {(["present", "absent"] as const).map((status) => (
                      <button
                        key={status}
                        type="button"
                        aria-pressed={student.attendance === status}
                        onClick={() => void attendance(student.id, student.attendance === status ? "unmarked" : status)}
                        className={`min-h-11 rounded-full px-4 text-sm font-semibold capitalize ${student.attendance === status ? (status === "present" ? "bg-emerald-700 text-white" : "bg-red-600 text-white") : "bg-white text-navy-900 ring-1 ring-line"}`}
                      >
                        {status}
                      </button>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          </Panel>
        )}
        {sheet.components.map((component) => (
          <Panel key={component.id} title={`${component.name} · ${Number(component.max_marks)} marks`} id={`component-${component.id}`}>
            <div className="space-y-5">
              {component.criteria.map((criterion) => (
                <fieldset key={criterion.id} className="rounded-2xl bg-surface p-4">
                  <legend className="sr-only">{criterion.title}</legend>
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <p className="font-semibold text-navy-900">
                      {criterion.title} <span className="font-normal text-muted">out of {Number(criterion.max_marks)}</span>
                    </p>
                    {present.length > 1 && open && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          const first = cells[key(criterion.id, present[0].id)]?.value;
                          if (first) present.slice(1).forEach((s) => void save(criterion, s.id, first));
                        }}
                      >
                        <Copy aria-hidden="true" className="size-4" /> Apply to all members
                      </Button>
                    )}
                  </div>
                  {criterion.bands.length > 0 && (
                    <p className="mt-1 text-xs text-muted">
                      {criterion.bands.map((b) => `${b.level[0].toUpperCase() + b.level.slice(1)} ${Number(b.min)}–${Number(b.max)}`).join(" · ")}
                    </p>
                  )}
                  <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {sheet.students.map((student) => {
                      const cell = cells[key(criterion.id, student.id)];
                      const id = `m-${criterion.id}-${student.id}`;
                      if (student.attendance === "absent")
                        return (
                          <p key={student.id} className="text-sm text-muted">
                            {student.name}: absent
                          </p>
                        );
                      return (
                        <div key={student.id}>
                          <label htmlFor={id} className="mb-1 block text-sm font-semibold text-ink">
                            {student.name}
                          </label>
                          <input
                            id={id}
                            inputMode="decimal"
                            disabled={!open}
                            defaultValue={cell?.value ?? ""}
                            key={cell?.version ?? "new"}
                            onBlur={(event) => {
                              if (event.target.value !== (cell?.value ?? "")) void save(criterion, student.id, event.target.value);
                            }}
                            aria-describedby={`${id}-state`}
                            className="block min-h-11 w-full rounded-xl border border-line bg-white px-4 text-lg font-semibold tabular focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-500/15 disabled:bg-surface"
                          />
                          <p id={`${id}-state`} className={`mt-1 text-xs ${cell?.error ? "text-critical" : "text-muted"}`} aria-live="polite">
                            {cell?.saving ? "Saving…" : cell?.error ?? (cell?.value ? "Saved" : "")}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                </fieldset>
              ))}
              <Field id={`remark-${component.id}`} label="Remark for the team" hint="Required before you submit. Students read it once results are published.">
                <Textarea
                  id={`remark-${component.id}`}
                  className="min-h-20"
                  disabled={!open}
                  value={remarks[component.id] ?? ""}
                  onChange={(event) => setRemarks((r) => ({ ...r, [component.id]: event.target.value }))}
                  aria-describedby={`remark-${component.id}-hint`}
                />
              </Field>
            </div>
          </Panel>
        ))}
        {open && <GeoCam phaseId={sheet.phase.id} teamId={sheet.team.id} />}
        {sheet.team.programme === "mini" && open && (
          <fieldset className="rounded-3xl bg-white p-5 ring-1 ring-line">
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
          <div className="sticky bottom-0 rounded-3xl border border-line bg-surface/95 p-4 backdrop-blur">
            <Button size="lg" pending={pending} onClick={() => void submit()}>
              Submit team
            </Button>
          </div>
        )}
      </div>
      {dialog}
    </>
  );
}

/** The presentation photo (ui-ux §5.4): back camera, location, the phone's time; flags are shown, never blocking. */
function GeoCam({ phaseId, teamId }: { phaseId: string; teamId: string }) {
  const video = useRef<HTMLVideoElement>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  useEffect(() => () => stream?.getTracks().forEach((track) => track.stop()), [stream]);

  async function start() {
    setStatus(null);
    try {
      const media = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      setStream(media);
      if (video.current) {
        video.current.srcObject = media;
        await video.current.play();
      }
    } catch {
      setStatus("The camera could not start. Allow camera access in the browser and try again.");
    }
  }

  async function capture() {
    if (!video.current) return;
    setPending(true);
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 1600 / Math.max(video.current.videoWidth, video.current.videoHeight));
    canvas.width = video.current.videoWidth * scale;
    canvas.height = video.current.videoHeight * scale;
    canvas.getContext("2d")?.drawImage(video.current, 0, 0, canvas.width, canvas.height);
    const photo = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.8));
    const position = await new Promise<GeolocationPosition | null>((resolve) =>
      navigator.geolocation ? navigator.geolocation.getCurrentPosition(resolve, () => resolve(null), { enableHighAccuracy: true, timeout: 15000 }) : resolve(null),
    );
    try {
      if (!photo) throw new Error("no photo");
      const saved = await api.snapshot({
        phase_id: phaseId,
        team_id: teamId,
        photo,
        lat: position?.coords.latitude,
        lng: position?.coords.longitude,
        accuracy_m: position?.coords.accuracy,
        client_time: new Date().toISOString(),
      });
      setStatus(saved.flags.length ? `Saved, flagged for review: ${saved.flags.join(", ").replaceAll("_", " ")}.` : "Saved.");
      stream?.getTracks().forEach((track) => track.stop());
      setStream(null);
    } catch (failure) {
      setStatus(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <Panel title="Presentation photo" id="geocam" description="One photo of the team presenting, with your location. It proves the presentation took place.">
      <div className="space-y-3">
        <video ref={video} playsInline muted className={`w-full max-w-md rounded-2xl bg-black ${stream ? "" : "hidden"}`} />
        <div className="flex gap-3">
          {!stream ? (
            <Button variant="secondary" onClick={() => void start()}>
              <Camera aria-hidden="true" className="size-4" /> Open the camera
            </Button>
          ) : (
            <Button pending={pending} onClick={() => void capture()}>
              <Camera aria-hidden="true" className="size-4" /> Take the photo
            </Button>
          )}
        </div>
        {status && <p className="text-sm text-ink" aria-live="polite">{status}</p>}
      </div>
    </Panel>
  );
}
