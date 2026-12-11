"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Search, Send, UserX, X } from "lucide-react";
import { AbsenceEmail } from "@/components/AbsenceEmail";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { MessageAudience } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES } from "@/lib/bank";
import { count, formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

type Tab = "students" | "absent";

/** Keeps the tab and choices in the address (?tab=&run=&phase=), so Back and links return to the same place. */
function remember(values: Record<string, string>) {
  const url = new URL(window.location.href);
  for (const [name, value] of Object.entries(values)) {
    if (value) url.searchParams.set(name, value);
    else url.searchParams.delete(name);
  }
  window.history.replaceState(null, "", url);
}

type Kind = MessageAudience["kind"];
const KINDS: { key: Kind; label: string }[] = [
  { key: "run_no_team", label: "Students of a run without a team" },
  { key: "run_all", label: "Every student of a run" },
  { key: "section", label: "A section" },
  { key: "batch", label: "A batch" },
  { key: "department", label: "The whole department" },
  { key: "teams", label: "Chosen teams" },
];
type PickedTeam = { id: string; code: string; title: string };

/** Messages (docs/plan/07 §5): one notice to many students, in their portal notifications and by email. */
export default function MessagesPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <Messages />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function Messages() {
  const me = useMe();
  const params = useSearchParams();
  // Emailing absent students is for the roles of attendance.notify (docs/plan/roles-and-permissions.md).
  const canEmailAbsent = me.person.roles.some((role) => ["super_admin", "dept_admin", "project_coordinator"].includes(role.role));
  const [tab, setTab] = useState<Tab>(canEmailAbsent && params.get("tab") === "absent" ? "absent" : "students");
  const history = useQuery("messages", api.messages);
  const tabs: { key: Tab; label: string; detail: string }[] = [
    { key: "students", label: "Message students", detail: "a run, section, batch or chosen teams" },
    ...(canEmailAbsent ? [{ key: "absent" as const, label: "Absent students", detail: "students, their guides and the dean" }] : []),
  ];
  return (
    <>
      <PageHeader
        eyebrow="Students"
        title="Messages"
        description="Every email the portal sends for you starts here: notices to many students, and the absence emails after a review. Each person also gets it in their notifications on the portal."
      />
      {tabs.length > 1 && (
        <nav aria-label="Kind of message" className="mb-6 border-b border-line">
          <ul className="flex flex-wrap gap-x-2">
            {tabs.map((item) => (
              <li key={item.key}>
                <button
                  type="button"
                  aria-current={tab === item.key ? "page" : undefined}
                  onClick={() => {
                    setTab(item.key);
                    remember({ tab: item.key === "absent" ? "absent" : "" });
                  }}
                  className={`-mb-px inline-flex min-h-11 items-end gap-2 border-b-2 px-3 pb-3 text-sm font-semibold transition-colors ${tab === item.key ? "border-brand-500 text-ink" : "border-transparent text-muted hover:text-ink"}`}
                >
                  {item.label} <span className="hidden font-normal text-muted sm:inline">· {item.detail}</span>
                </button>
              </li>
            ))}
          </ul>
        </nav>
      )}
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[1.1fr_1fr]">
        {tab === "absent" ? <AbsentStudents onSent={history.reload} /> : <Compose onSent={history.reload} />}
        <Panel title="Sent" description="Messages and absence emails you and your department have sent.">
          {history.error && <Notice tone="error">{history.error}</Notice>}
          {!history.data && !history.error && <Loading />}
          {history.data && history.data.length === 0 && <EmptyState title="Nothing sent yet">Messages you send appear here.</EmptyState>}
          {history.data && history.data.length > 0 && (
            <TableFrame label="Sent messages" minWidth="min-w-[520px]">
              <thead>
                <tr>
                  <th className={thClass}>Message</th>
                  <th className={thClass}>To</th>
                  <th className={thClass}>Sent</th>
                </tr>
              </thead>
              <tbody>
                {history.data.map((message) => (
                  <tr key={message.id}>
                    <td className={tdClass}>
                      {message.kind === "absence" && (
                        <span className="mb-1 block">
                          <Pill tone="amber">Absence emails</Pill>
                        </span>
                      )}
                      <span className="font-semibold text-navy-900">{message.title}</span>
                      <span className="mt-0.5 line-clamp-2 block text-xs text-muted">{message.body}</span>
                    </td>
                    <td className={tdClass}>
                      {message.to}
                      <span className="block text-xs text-muted">{count(message.recipients, message.kind === "absence" ? "email" : "student")}</span>
                    </td>
                    <td className={`${tdClass} whitespace-nowrap`}>
                      {formatDateTime(message.sent_at)}
                      <span className="block text-xs text-muted">{message.sent_by}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </TableFrame>
          )}
        </Panel>
      </div>
    </>
  );
}

/** Absence emails (11 Dec 2026): choose the run and the review, then email its absent students, their guides and the dean. */
function AbsentStudents({ onSent }: { onSent: () => void }) {
  const params = useSearchParams();
  const runs = useQuery("programme-runs", () => api.programmeRuns());
  const [runId, setRunId] = useState(params.get("run") ?? "");
  const [phaseId, setPhaseId] = useState(params.get("phase") ?? "");
  const phases = useQuery(runId ? `phases-${runId}` : null, () => api.phases(runId));
  const opened = (phases.data ?? []).filter((phase) => phase.state !== "draft");
  const phase = opened.find((item) => item.id === phaseId);
  return (
    <div className="space-y-6">
      <Panel title="Choose the review" description="Absence emails go out per review. Only reviews that have opened are listed.">
        {(runs.error || phases.error) && <Notice tone="error">{runs.error ?? phases.error}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="absent-run" label="Programme run">
            <Select
              id="absent-run"
              value={runId}
              onChange={(event) => {
                setRunId(event.target.value);
                setPhaseId("");
                remember({ run: event.target.value, phase: "" });
              }}
            >
              <option value="">{runs.data ? "Choose" : "Loading…"}</option>
              {runs.data?.map((run) => (
                <option key={run.id} value={run.id}>
                  {run.batch} · {PROGRAMMES[run.programme]}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="absent-phase" label="Review">
            <Select
              id="absent-phase"
              value={phase ? phaseId : ""}
              disabled={!phases.data}
              onChange={(event) => {
                setPhaseId(event.target.value);
                remember({ phase: event.target.value });
              }}
            >
              <option value="">{phases.data && opened.length === 0 ? "No review has opened yet" : "Choose"}</option>
              {opened.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name} ({item.state})
                </option>
              ))}
            </Select>
          </Field>
        </div>
      </Panel>
      {phase ? (
        <AbsenceEmail key={phase.id} phaseId={phase.id} state={phase.state} onSent={onSent} />
      ) : (
        <EmptyState title="No review chosen">
          <span className="inline-flex items-center gap-2">
            <UserX aria-hidden="true" className="size-4" /> Choose a run and a review to see who was absent and email them.
          </span>
        </EmptyState>
      )}
    </div>
  );
}

function Compose({ onSent }: { onSent: () => void }) {
  const params = useSearchParams();
  const askedKind = KINDS.find((kind) => kind.key === params.get("audience"))?.key;
  const [kind, setKind] = useState<Kind>(askedKind ?? "run_no_team");
  const [picked, setPicked] = useState<PickedTeam[]>([]);
  const [choice, setChoice] = useState(params.get("run") ?? "");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const runs = useQuery(kind.startsWith("run") ? "message-runs" : null, () => api.registrationWindows());
  const sections = useQuery(kind === "section" ? "message-sections" : null, () => api.sections());
  const batches = useQuery(kind === "batch" ? "message-batches" : null, () => api.batches());
  const departments = useQuery(kind === "department" ? "message-departments" : null, api.departments);
  const options: { value: string; label: string }[] =
    kind === "section"
      ? (sections.data ?? []).map((section) => ({ value: section.id, label: section.label }))
      : kind === "batch"
        ? (batches.data ?? []).map((batch) => ({ value: batch.id, label: batch.name }))
        : kind === "department"
          ? (departments.data ?? []).filter((department) => department.active).map((department) => ({ value: String(department.id), label: `${department.code}: ${department.name}` }))
          : (runs.data ?? []).map((run) => ({ value: run.run_id, label: `${run.department} · ${run.run}` }));
  const chosen = options.some((option) => option.value === choice) ? choice : (options[0]?.value ?? "");
  const audience: MessageAudience | null =
    kind === "teams"
      ? picked.length > 0
        ? { kind, team_ids: picked.map((team) => team.id) }
        : null
      : !chosen
        ? null
        : kind === "department"
          ? { kind, department_id: Number(chosen) }
          : kind === "batch"
            ? { kind, batch_id: chosen }
            : kind === "section"
              ? { kind, section_id: chosen }
              : { kind, run_id: chosen };
  const preview = useQuery(audience ? `message-preview-${JSON.stringify(audience)}` : null, () => api.previewMessage(audience as MessageAudience));
  const loadingOptions = [runs, sections, batches, departments].some((query) => query.loading);
  const optionsError = [runs, sections, batches, departments].find((query) => query.error)?.error;

  return (
    <Panel title="New message">
      <form
        className="space-y-4"
        onSubmit={async (event) => {
          event.preventDefault();
          if (!audience) return;
          setBusy(true);
          setError(null);
          setDone(null);
          try {
            const sent = await api.sendMessage({ audience, title: title.trim(), body: body.trim(), link: link.trim() || null });
            setDone(`Sent to ${count(sent.recipients, "student")} (${sent.to}).`);
            setTitle("");
            setBody("");
            setLink("");
            onSent();
          } catch (failure) {
            setError(errorMessage(failure));
          } finally {
            setBusy(false);
          }
        }}
      >
        {done && <Notice tone="success">{done}</Notice>}
        {(error || optionsError) && <Notice tone="error">{error ?? optionsError}</Notice>}
        <div className="grid grid-cols-1 gap-4">
          <Field id="message-kind" label="Send to">
            <Select id="message-kind" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
              {KINDS.map((option) => (
                <option key={option.key} value={option.key}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          {kind === "teams" ? (
            <TeamPicker picked={picked} onChange={setPicked} />
          ) : (
            <Field id="message-choice" label={kind === "section" ? "Section" : kind === "batch" ? "Batch" : kind === "department" ? "Department" : "Programme run"}>
              <Select id="message-choice" value={chosen} onChange={(e) => setChoice(e.target.value)} disabled={options.length === 0}>
                {options.length === 0 && <option value="">{loadingOptions ? "Loading…" : "Nothing to choose"}</option>}
                {options.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </Select>
            </Field>
          )}
        </div>
        <p role="status" className="text-sm font-semibold text-navy-900">
          {preview.error ? (
            <span className="text-critical">{preview.error}</span>
          ) : preview.data ? (
            `Goes to ${count(preview.data.recipients, "student")}: ${preview.data.label}.`
          ) : audience ? (
            "Counting students…"
          ) : (
            ""
          )}
        </p>
        <Field id="message-title" label="Subject" hint="Say what it is about, e.g. Team registration closes on Friday.">
          <Input id="message-title" value={title} onChange={(e) => setTitle(e.target.value)} required minLength={5} maxLength={120} />
        </Field>
        <Field id="message-body" label="Message" hint="Say what happened and what students should do next.">
          <Textarea id="message-body" value={body} onChange={(e) => setBody(e.target.value)} required maxLength={2000} rows={6} />
        </Field>
        <Field id="message-link" label="Link to a portal page" optional hint="For example /team/ to form a team or /schedule/ for the agenda.">
          <Input id="message-link" value={link} onChange={(e) => setLink(e.target.value)} maxLength={200} placeholder="/team/" />
        </Field>
        <Button type="submit" pending={busy} disabled={!audience || !preview.data || preview.data.recipients === 0}>
          <Send aria-hidden="true" className="size-4" />
          {preview.data ? `Send to ${count(preview.data.recipients, "student")}` : "Send"}
        </Button>
      </form>
    </Panel>
  );
}

/** Find teams by code, title, or a member's name or roll number, and add them to the message's audience. */
function TeamPicker({ picked, onChange }: { picked: PickedTeam[]; onChange: (teams: PickedTeam[]) => void }) {
  const [search, setSearch] = useState("");
  const q = search.trim();
  const found = useQuery(q.length >= 2 ? `message-teams-${q}` : null, () => api.teams({ q, limit: 15 }));
  const chosen = new Set(picked.map((team) => team.id));
  const results = (found.data?.items ?? []).filter((team) => team.status !== "withdrawn");
  return (
    <div className="space-y-3">
      <Field id="message-teams" label="Find teams" hint="Team code, title, or a member's name or roll number.">
        <div className="relative">
          <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input id="message-teams" value={search} onChange={(e) => setSearch(e.target.value)} className="pl-10" placeholder="e.g. MJ26-CSE-004" autoComplete="off" />
        </div>
      </Field>
      {found.error && <Notice tone="error">{found.error}</Notice>}
      {q.length >= 2 && found.data && results.length === 0 && <p className="text-sm text-muted">No teams match.</p>}
      {results.length > 0 && (
        <ul className="max-h-64 divide-y divide-line overflow-y-auto rounded-2xl ring-1 ring-line" aria-label="Matching teams">
          {results.map((team) => (
            <li key={team.id}>
              <label className="flex cursor-pointer items-start gap-3 px-4 py-2.5 text-sm hover:bg-surface">
                <input
                  type="checkbox"
                  className="mt-1 size-4"
                  checked={chosen.has(team.id)}
                  onChange={(e) =>
                    onChange(e.target.checked ? [...picked, { id: team.id, code: team.code, title: team.title }] : picked.filter((item) => item.id !== team.id))
                  }
                />
                <span className="min-w-0">
                  <span className="font-semibold text-navy-900">{team.code}</span>
                  <span className="block truncate text-muted">{team.title || "No project yet"} · {count(team.members.length, "student")}</span>
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
      {picked.length > 0 && (
        <div>
          <p className="mb-2 text-sm font-semibold text-navy-900">Chosen ({picked.length})</p>
          <ul className="flex flex-wrap gap-2">
            {picked.map((team) => (
              <li key={team.id} className="inline-flex items-center gap-1 rounded-full bg-surface py-1 pl-3 pr-1 text-sm ring-1 ring-line">
                {team.code}
                <button
                  type="button"
                  aria-label={`Remove ${team.code}`}
                  onClick={() => onChange(picked.filter((item) => item.id !== team.id))}
                  className="inline-flex size-7 items-center justify-center rounded-full text-muted hover:bg-white hover:text-ink"
                >
                  <X aria-hidden="true" className="size-4" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
