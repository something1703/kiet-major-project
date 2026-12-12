"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";
import { BellRing, Bold, Eye, Italic, Link2, List, ListOrdered, MailCheck, PenLine, Search, Send, UserX, X, type LucideIcon } from "lucide-react";
import { AbsenceEmail } from "@/components/AbsenceEmail";
import { PendingMarking } from "@/components/PendingMarking";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { MessageAudience, MessageDraft } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES } from "@/lib/bank";
import { count, formatDateTime } from "@/lib/format";
import { plainText } from "@/lib/rich-text";
import { useQuery } from "@/lib/use-query";

type Tab = "students" | "marking" | "absent";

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

/** Roles of attendance.notify and marking.remind (docs/plan/roles-and-permissions.md); the server checks the department. */
const ABSENCE_SENDERS = ["super_admin", "dept_admin", "project_coordinator"];
const REMINDER_SENDERS = ["super_admin", "dean", "dept_admin", "project_coordinator"];

function Messages() {
  const me = useMe();
  const params = useSearchParams();
  const held = (roles: string[]) => me.person.roles.some((role) => roles.includes(role.role));
  const canEmailAbsent = held(ABSENCE_SENDERS);
  const canRemind = held(REMINDER_SENDERS);
  const tabs: { key: Tab; label: string; detail: string; Icon: LucideIcon }[] = [
    { key: "students", label: "Message students", detail: "A notice to a run, section, batch or chosen teams.", Icon: Send },
    ...(canRemind
      ? [{ key: "marking" as const, label: "Pending marking", detail: "Remind judges and guides who have not given marks; the dean gets the list.", Icon: BellRing }]
      : []),
    ...(canEmailAbsent ? [{ key: "absent" as const, label: "Absent students", detail: "Email the students absent at a review, their guides and the dean.", Icon: UserX }] : []),
  ];
  const asked = params.get("tab");
  const [tab, setTab] = useState<Tab>(tabs.find((item) => item.key === asked)?.key ?? "students");
  const history = useQuery("messages", api.messages);
  return (
    <>
      <PageHeader
        eyebrow="Emails"
        title="Messages and reminders"
        description="Every email the portal sends for you starts here. Choose what to send. Each person also gets it in their notifications on the portal."
      />
      {tabs.length > 1 && (
        <nav aria-label="What to send" className="mb-6">
          <ul className={`grid gap-3 ${tabs.length === 3 ? "md:grid-cols-3" : "sm:grid-cols-2"}`}>
            {tabs.map(({ key, label, detail, Icon }) => {
              const active = tab === key;
              return (
                <li key={key}>
                  <button
                    type="button"
                    aria-current={active ? "page" : undefined}
                    onClick={() => {
                      setTab(key);
                      remember({ tab: key === "students" ? "" : key });
                    }}
                    className={`flex h-full w-full items-start gap-3 rounded-3xl p-4 text-left ring-1 transition ${active ? "bg-navy-900 text-white ring-navy-900" : "bg-white ring-line hover:-translate-y-0.5 hover:ring-navy-900/30"}`}
                  >
                    <span className={`flex size-10 shrink-0 items-center justify-center rounded-2xl ${active ? "bg-brand-500 text-white" : "bg-brand-50 text-brand-600"}`}>
                      <Icon aria-hidden="true" className="size-5" />
                    </span>
                    <span>
                      <span className="block font-display text-base font-bold">{label}</span>
                      <span className={`mt-0.5 block text-sm ${active ? "text-white/75" : "text-muted"}`}>{detail}</span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>
      )}
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[1.1fr_1fr]">
        {tab === "students" ? (
          <Compose onSent={history.reload} />
        ) : (
          <ReviewEmails key={tab} kind={tab} onSent={history.reload} />
        )}
        <Panel title="Sent" description="Messages, reminders and absence emails you and your department have sent.">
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
                      {message.kind !== "message" && (
                        <span className="mb-1 block">
                          <Pill tone={message.kind === "absence" ? "amber" : "sky"}>{message.kind === "absence" ? "Absence emails" : "Marking reminders"}</Pill>
                        </span>
                      )}
                      <span className="font-semibold text-navy-900">{message.title}</span>
                      <span className="mt-0.5 line-clamp-2 block text-xs text-muted">{plainText(message.body)}</span>
                    </td>
                    <td className={tdClass}>
                      {message.to}
                      <span className="block text-xs text-muted">{count(message.recipients, message.kind === "message" ? "student" : "email")}</span>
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

/**
 * Emails about one review: the absent students (11 Dec 2026) or the faculty with marks still to give (12 Dec 2026).
 * Choose the run and the review; with one run or one opened review, it is chosen for you.
 */
function ReviewEmails({ kind, onSent }: { kind: "absent" | "marking"; onSent: () => void }) {
  const params = useSearchParams();
  const runs = useQuery("programme-runs", () => api.programmeRuns());
  const [runChoice, setRunId] = useState(params.get("run") ?? "");
  const runId = runChoice || (runs.data?.length === 1 ? runs.data[0].id : "");
  const [phaseChoice, setPhaseId] = useState(params.get("phase") ?? "");
  const phases = useQuery(runId ? `phases-${runId}` : null, () => api.phases(runId));
  const opened = (phases.data ?? []).filter((phase) => phase.state !== "draft");
  const phaseId = phaseChoice || (opened.length === 1 ? opened[0].id : "");
  const phase = opened.find((item) => item.id === phaseId);
  const what = kind === "absent" ? "who was absent and email them" : "who still has marks to give and remind them";
  return (
    <div className="space-y-6">
      <Panel title="Choose the review" description={kind === "absent" ? "Absence emails go out per review. Only reviews that have opened are listed." : "Reminders go out per review. Only reviews that have opened are listed."}>
        {(runs.error || phases.error) && <Notice tone="error">{runs.error ?? phases.error}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id={`${kind}-run`} label="Programme run">
            <Select
              id={`${kind}-run`}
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
          <Field id={`${kind}-phase`} label="Review">
            <Select
              id={`${kind}-phase`}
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
        kind === "absent" ? (
          <AbsenceEmail key={phase.id} phaseId={phase.id} state={phase.state} onSent={onSent} />
        ) : (
          <PendingMarking key={phase.id} phaseId={phase.id} state={phase.state} onSent={onSent} />
        )
      ) : (
        <EmptyState title="No review chosen">
          <span className="inline-flex items-center gap-2">
            {kind === "absent" ? <UserX aria-hidden="true" className="size-4" /> : <BellRing aria-hidden="true" className="size-4" />} Choose a run and a review to see {what}.
          </span>
        </EmptyState>
      )}
    </div>
  );
}

/** Roles that message students by run, section, batch or department; a guide without one of them messages only their teams. */
const GROUP_SENDERS = ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator"];

function Compose({ onSent }: { onSent: () => void }) {
  const me = useMe();
  const params = useSearchParams();
  const guideOnly = !me.person.roles.some((role) => GROUP_SENDERS.includes(role.role));
  const askedKind = KINDS.find((kind) => kind.key === params.get("audience"))?.key;
  const [kind, setKind] = useState<Kind>(guideOnly ? "teams" : (askedKind ?? "run_no_team"));
  const [picked, setPicked] = useState<PickedTeam[]>([]);
  const [choice, setChoice] = useState(params.get("run") ?? "");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [link, setLink] = useState("");
  const [view, setView] = useState<"write" | "preview">("write");
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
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
  const draft = { audience, title: title.trim(), body: body.trim(), link: link.trim() || null };
  const ready = draft.title.length >= 5 && draft.body.length > 0;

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
            const sent = await api.sendMessage({ audience, title: draft.title, body: draft.body, link: draft.link });
            setDone(`Sent to ${count(sent.recipients, "student")} (${sent.to}). Replies come to your email.`);
            setTitle("");
            setBody("");
            setLink("");
            setView("write");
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
          {guideOnly ? (
            <MyTeamsPicker picked={picked} onChange={setPicked} />
          ) : (
            <>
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
            </>
          )}
        </div>
        <p role="status" className="text-sm font-semibold text-navy-900">
          {preview.error ? (
            <span className="text-critical">{preview.error}</span>
          ) : preview.data ? (
            `Goes to ${count(preview.data.recipients, "student")}: ${preview.data.label}.`
          ) : audience ? (
            "Counting students…"
          ) : guideOnly ? (
            "Choose one or more of your teams."
          ) : (
            ""
          )}
        </p>
        <Field id="message-title" label="Subject" hint="Say what it is about, e.g. Team registration closes on Friday.">
          <Input id="message-title" value={title} onChange={(e) => setTitle(e.target.value)} required minLength={5} maxLength={120} />
        </Field>

        <div>
          <div role="tablist" aria-label="Write or preview the email" className="mb-2 flex gap-1">
            {(["write", "preview"] as const).map((key) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={view === key}
                onClick={() => setView(key)}
                className={`inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-sm font-semibold transition ${view === key ? "bg-navy-900 text-white" : "text-muted hover:bg-surface hover:text-ink"}`}
              >
                {key === "write" ? <PenLine aria-hidden="true" className="size-4" /> : <Eye aria-hidden="true" className="size-4" />}
                {key === "write" ? "Write" : "Preview email"}
              </button>
            ))}
          </div>
          {view === "write" ? (
            <MessageEditor value={body} onChange={setBody} />
          ) : (
            <EmailPreview draft={draft} ready={ready} />
          )}
        </div>

        <Field id="message-link" label="Button to a portal page" optional hint="Adds an “Open in KIET Projects” button, e.g. /team/ to form a team or /schedule/ for the agenda.">
          <Input id="message-link" value={link} onChange={(e) => setLink(e.target.value)} maxLength={200} placeholder="/team/" />
        </Field>
        <p className="text-sm text-muted">
          Replies come to you at <span className="font-semibold text-ink">{me.person.email}</span>.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" pending={busy} disabled={!audience || !preview.data || preview.data.recipients === 0}>
            <Send aria-hidden="true" className="size-4" />
            {preview.data ? `Send to ${count(preview.data.recipients, "student")}` : "Send"}
          </Button>
          <Button
            variant="secondary"
            pending={testing}
            disabled={!ready}
            onClick={async () => {
              setTesting(true);
              setError(null);
              setDone(null);
              try {
                const sent = await api.sendTestMessage(draft);
                setDone(`Test sent to ${sent.to} only. It arrives in a minute or two; nobody else gets it.`);
              } catch (failure) {
                setError(errorMessage(failure));
              } finally {
                setTesting(false);
              }
            }}
          >
            <MailCheck aria-hidden="true" className="size-4" />
            Send a test to me
          </Button>
        </div>
      </form>
    </Panel>
  );
}

type Tool = "bold" | "italic" | "bullets" | "numbers" | "link";
const TOOLS: { key: Tool; label: string; Icon: LucideIcon }[] = [
  { key: "bold", label: "Bold", Icon: Bold },
  { key: "italic", label: "Italic", Icon: Italic },
  { key: "bullets", label: "Bulleted list", Icon: List },
  { key: "numbers", label: "Numbered list", Icon: ListOrdered },
  { key: "link", label: "Link", Icon: Link2 },
];

const MARKS_HELP = "**bold**, *italic*, “- ” for a bullet, “1. ” for a numbered item, [words](/team/) for a link.";

/** The message box with a toolbar that writes the formatting marks (lib/rich-text.tsx, the same as the email). */
function MessageEditor({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const box = useRef<HTMLTextAreaElement>(null);

  function apply(edit: (text: string, start: number, end: number) => { text: string; start: number; end: number }) {
    const element = box.current;
    if (!element) return;
    const next = edit(element.value, element.selectionStart, element.selectionEnd);
    if (next.text.length > 2000) return;
    // Change the box and its selection at once, so typing straight after a click lands in the right place; React then
    // sees the same value and leaves the cursor alone.
    element.value = next.text;
    element.focus();
    element.setSelectionRange(next.start, next.end);
    onChange(next.text);
  }

  /** **…** or *…* around the selection, or around a word to type over. */
  const wrap = (mark: string, placeholder: string) =>
    apply((text, start, end) => {
      const words = text.slice(start, end) || placeholder;
      return { text: text.slice(0, start) + mark + words + mark + text.slice(end), start: start + mark.length, end: start + mark.length + words.length };
    });

  /** "- " or "1. " at the start of each selected line. */
  const list = (numbered: boolean) =>
    apply((text, start, end) => {
      const from = text.lastIndexOf("\n", start - 1) + 1;
      const toBreak = text.indexOf("\n", end);
      const to = toBreak === -1 ? text.length : toBreak;
      const lines = text.slice(from, to).split("\n");
      const marked = lines.map((line, i) => `${numbered ? `${i + 1}. ` : "- "}${line.replace(/^([-*•]|\d{1,3}[.)])\s+/, "")}`).join("\n");
      return { text: text.slice(0, from) + marked + text.slice(to), start: from + marked.length, end: from + marked.length };
    });

  const addLink = () =>
    apply((text, start, end) => {
      const words = text.slice(start, end) || "link words";
      const inserted = `[${words}](/team/)`;
      // Select the address so it can be typed over straight away.
      const addressStart = start + words.length + 3;
      return { text: text.slice(0, start) + inserted + text.slice(end), start: addressStart, end: addressStart + "/team/".length };
    });

  function use(tool: Tool) {
    if (tool === "bold") wrap("**", "bold words");
    else if (tool === "italic") wrap("*", "italic words");
    else if (tool === "bullets") list(false);
    else if (tool === "numbers") list(true);
    else addLink();
  }

  return (
    <Field id="message-body" label="Message" hint={`Say what happened and what students should do next. Formatting: ${MARKS_HELP}`}>
      <div className="overflow-hidden rounded-2xl ring-1 ring-line focus-within:ring-2 focus-within:ring-brand-500">
        <div role="toolbar" aria-label="Formatting" aria-controls="message-body" className="flex flex-wrap gap-1 border-b border-line bg-surface px-2 py-1.5">
          {TOOLS.map(({ key, label, Icon }) => (
            <button
              key={label}
              type="button"
              title={label}
              aria-label={label}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => use(key)}
              className="inline-flex size-11 items-center justify-center rounded-xl text-navy-900 transition hover:bg-white"
            >
              <Icon aria-hidden="true" className="size-4" />
            </button>
          ))}
        </div>
        <Textarea
          ref={box}
          id="message-body"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          required
          maxLength={2000}
          rows={8}
          className="rounded-none border-0 shadow-none ring-0 focus:ring-0"
          onKeyDown={(event) => {
            if (!(event.metaKey || event.ctrlKey)) return;
            const key = event.key.toLowerCase();
            if (key === "b" || key === "i") {
              event.preventDefault();
              use(key === "b" ? "bold" : "italic");
            }
          }}
        />
      </div>
      <p className="mt-1 text-right text-xs text-muted">{value.length} / 2000</p>
    </Field>
  );
}

/** The email exactly as the server will send it (same template), in a frame that runs nothing. */
function EmailPreview({ draft, ready }: { draft: MessageDraft; ready: boolean }) {
  const email = useQuery(ready ? `message-email-${JSON.stringify(draft)}` : null, () => api.previewMessageEmail(draft));
  if (!ready) return <Notice>Write a subject (at least 5 characters) and the message to see the email.</Notice>;
  if (email.error) return <Notice tone="error">{email.error}</Notice>;
  if (!email.data) return <Loading label="Making the preview" />;
  const shown = email.data;
  return (
    <div className="space-y-3">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-2xl bg-surface px-4 py-3 text-sm">
        <dt className="text-muted">Subject</dt>
        <dd className="font-semibold text-ink">{shown.subject}</dd>
        <dt className="text-muted">Replies to</dt>
        <dd className="text-ink">{shown.reply_to}</dd>
        <dt className="text-muted">Greeting</dt>
        <dd className="text-ink">
          {shown.greeting_name ? `Uses each student's name, e.g. ${shown.greeting_name}` : "Uses each student's name (choose who gets it to see one)"}
        </dd>
      </dl>
      <iframe title="Email preview" sandbox="" srcDoc={shown.html} className="h-[560px] w-full rounded-2xl bg-white ring-1 ring-line" />
    </div>
  );
}

/** A guide picks among the teams they guide. */
function MyTeamsPicker({ picked, onChange }: { picked: PickedTeam[]; onChange: (teams: PickedTeam[]) => void }) {
  const teams = useQuery("message-my-teams", () => api.teams({ mine: true, limit: 200 }));
  const chosen = new Set(picked.map((team) => team.id));
  const list = (teams.data?.items ?? []).filter((team) => team.status !== "withdrawn");
  if (teams.error) return <Notice tone="error">{teams.error}</Notice>;
  if (!teams.data) return <Loading label="Loading your teams" />;
  if (list.length === 0) return <EmptyState title="No teams to message">You can message the teams you guide. None are assigned to you yet.</EmptyState>;
  const all = list.every((team) => chosen.has(team.id));
  return (
    <fieldset className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <legend className="text-sm font-semibold text-navy-900">Send to the teams you guide</legend>
        <Button variant="link" onClick={() => onChange(all ? [] : list.map((team) => ({ id: team.id, code: team.code, title: team.title })))}>
          {all ? "Clear" : "Choose all"}
        </Button>
      </div>
      <ul className="max-h-72 divide-y divide-line overflow-y-auto rounded-2xl ring-1 ring-line" aria-label="Your teams">
        {list.map((team) => (
          <li key={team.id}>
            <label className="flex min-h-11 cursor-pointer items-start gap-3 px-4 py-2.5 text-sm hover:bg-surface">
              <input
                type="checkbox"
                className="mt-1 size-4"
                checked={chosen.has(team.id)}
                onChange={(e) => onChange(e.target.checked ? [...picked, { id: team.id, code: team.code, title: team.title }] : picked.filter((item) => item.id !== team.id))}
              />
              <span className="min-w-0">
                <span className="font-semibold text-navy-900">{team.code}</span>
                <span className="block truncate text-muted">
                  {team.title || "No project yet"} · {count(team.members.length, "student")}
                </span>
              </span>
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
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
