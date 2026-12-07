"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Check, Download, Mail, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatTile } from "@/components/charts/Charts";
import { SignedIn } from "@/components/SignedIn";
import { REQUEST_STATUS } from "@/components/teams/TeamRequests";
import { useReason } from "@/components/useReason";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { RegistrationWindow, RoleName, RunWindows, TeamRequest } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES } from "@/lib/bank";
import { count, formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const TABS = [
  { key: "windows", label: "Windows", roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator"] },
  { key: "accounts", label: "Account requests", roles: ["super_admin", "dept_admin", "project_coordinator", "class_coordinator"] },
  { key: "teams", label: "Team requests", roles: ["super_admin", "dept_admin", "project_coordinator"] },
  { key: "tracking", label: "Tracking", roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator"] },
] as const satisfies readonly { key: string; label: string; roles: RoleName[] }[];
type TabKey = (typeof TABS)[number]["key"];

const WINDOW_STATE: Record<RegistrationWindow["state"], { label: string; tone: "green" | "sky" | "slate" }> = {
  open: { label: "Open", tone: "green" },
  upcoming: { label: "Upcoming", tone: "sky" },
  closed: { label: "Closed", tone: "slate" },
};

/** Registration (docs/plan/07): when students may register and form teams, the requests waiting for a decision, and who is still missing. */
export default function RegistrationPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <Registration />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function Registration() {
  const me = useMe();
  const router = useRouter();
  const params = useSearchParams();
  const roles = new Set(me.person.roles.map((role) => role.role));
  const tabs = TABS.filter((tab) => tab.roles.some((role) => roles.has(role)));
  const asked = params.get("tab");
  const tab: TabKey = tabs.find((item) => item.key === asked)?.key ?? tabs[0]?.key ?? "windows";
  const windows = useQuery("registration-windows", () => api.registrationWindows());
  return (
    <>
      <PageHeader
        eyebrow="Students"
        title="Registration"
        description="Open registration for a batch, then check students' account requests and team requests, and follow up with those still missing."
      />
      <div role="tablist" aria-label="Registration" className="mb-6 flex flex-wrap gap-1 rounded-3xl bg-surface p-1 ring-1 ring-line sm:inline-flex sm:rounded-full">
        {tabs.map((item) => (
          <button
            key={item.key}
            role="tab"
            type="button"
            aria-selected={tab === item.key}
            onClick={() => router.replace(`/staff/registration/?tab=${item.key}`)}
            className={`min-h-9 rounded-full px-4 text-sm font-semibold transition ${tab === item.key ? "bg-navy-900 text-white" : "text-navy-900 hover:bg-white"}`}
          >
            {item.label}
          </button>
        ))}
      </div>
      {windows.error && <Notice tone="error">{windows.error}</Notice>}
      {tab === "windows" && (windows.data ? <Windows runs={windows.data} reload={windows.reload} /> : !windows.error && <Loading />)}
      {tab === "accounts" && <Accounts />}
      {tab === "teams" && <Teams runs={windows.data ?? []} />}
      {tab === "tracking" && (windows.data ? <Tracking runs={windows.data} initial={params.get("run")} /> : !windows.error && <Loading />)}
    </>
  );
}

// ---------- Windows ----------

const IST_OFFSET = 330 * 60_000;
/** A datetime-local value, read and written in IST whatever the browser's own time zone. */
const toIstInput = (iso: string) => new Date(Date.parse(iso) + IST_OFFSET).toISOString().slice(0, 16);
const fromIstInput = (value: string) => new Date(Date.parse(`${value}:00Z`) - IST_OFFSET).toISOString();

function Windows({ runs, reload }: { runs: RunWindows[]; reload: () => void }) {
  if (runs.length === 0)
    return <EmptyState title="No programme runs">Registration opens per programme run. Create the batch&apos;s Major or Mini Project run on Programmes first.</EmptyState>;
  return (
    <div className="space-y-6">
      <Notice tone="info">
        <strong>Accounts</strong>: students without an account register with their KIET Google account while it is open (an open window on any of a
        batch&apos;s runs lets the whole batch register). <strong>Teams</strong>: students ask for their team while it is open. Times are in IST.
      </Notice>
      {runs.map((run) => (
        <Panel key={run.run_id} title={run.run.includes(PROGRAMMES[run.programme]) ? run.run : `${PROGRAMMES[run.programme]}: ${run.run}`} description={`${run.department} · ${run.batch} · teams of ${run.team_min} to ${run.team_max}`}>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <WindowEditor run={run} kind="account" reload={reload} />
            <WindowEditor run={run} kind="team" reload={reload} />
          </div>
          <div className="mt-4">
            <Link href={`/staff/registration/?tab=tracking&run=${run.run_id}`} className="text-sm font-semibold text-brand-600 hover:underline">
              See who has registered
            </Link>
          </div>
        </Panel>
      ))}
    </div>
  );
}

function WindowEditor({ run, kind, reload }: { run: RunWindows; kind: "account" | "team"; reload: () => void }) {
  const current = run[kind];
  const [editing, setEditing] = useState(false);
  const [opens, setOpens] = useState(() => toIstInput(current?.opens_at ?? new Date().toISOString()));
  const [closes, setCloses] = useState(() => toIstInput(current?.closes_at ?? new Date(Date.now() + 14 * 86_400_000).toISOString()));
  const [note, setNote] = useState(current?.note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const title = kind === "account" ? "Account registration" : "Team registration";
  const run_ = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      setEditing(false);
      reload();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="rounded-2xl bg-surface p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-navy-900">{title}</h3>
        {current ? <Pill tone={WINDOW_STATE[current.state].tone}>{WINDOW_STATE[current.state].label}</Pill> : <Pill>Not set</Pill>}
      </div>
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {editing ? (
        <form
          className="mt-3 space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            void run_(() => api.setRegistrationWindow(run.run_id, kind, { opens_at: fromIstInput(opens), closes_at: fromIstInput(closes), note: note.trim() }));
          }}
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field id={`${run.run_id}-${kind}-opens`} label="Opens (IST)">
              <Input id={`${run.run_id}-${kind}-opens`} type="datetime-local" value={opens} onChange={(e) => setOpens(e.target.value)} required />
            </Field>
            <Field id={`${run.run_id}-${kind}-closes`} label="Closes (IST)">
              <Input id={`${run.run_id}-${kind}-closes`} type="datetime-local" value={closes} onChange={(e) => setCloses(e.target.value)} required />
            </Field>
          </div>
          <Field id={`${run.run_id}-${kind}-note`} label="Note for students" optional>
            <Input id={`${run.run_id}-${kind}-note`} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" size="sm" pending={busy}>
              Save
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <>
          <p className="mt-2 text-sm text-muted">
            {current ? `${formatDateTime(current.opens_at)} to ${formatDateTime(current.closes_at)}` : "Students cannot do this yet."}
          </p>
          {current?.note && <p className="mt-1 text-sm text-ink">{current.note}</p>}
          {run.can_edit && (
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" onClick={() => setEditing(true)}>
                {current ? "Change dates" : "Set dates"}
              </Button>
              {current && current.state !== "closed" && (
                <Button variant="ghost" size="sm" pending={busy} onClick={() => void run_(() => api.closeRegistrationWindow(run.run_id, kind))}>
                  Close now
                </Button>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}

// ---------- Account requests ----------

function Accounts() {
  const [status, setStatus] = useState<"pending" | "approved" | "rejected">("pending");
  const list = useQuery(`registrations-${status}`, () => api.registrations(status));
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const after = (message: string) => {
    setSelected(new Set());
    setDone(message);
    list.reload();
  };
  const { ask, dialog } = useReason(() => after("Rejected. The students are emailed the reason and can correct their details."));
  const rows = list.data ?? [];
  const toggle = (id: string) =>
    setSelected((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const ids = [...selected].filter((id) => rows.some((row) => row.id === id));
  return (
    <>
      {dialog}
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <Field id="registration-status" label="Show">
          <Select
            id="registration-status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value as typeof status);
              setSelected(new Set());
            }}
          >
            <option value="pending">Waiting for a decision</option>
            <option value="approved">Approved</option>
            <option value="rejected">Not approved</option>
          </Select>
        </Field>
        {status === "pending" && rows.length > 0 && (
          <div className="flex flex-wrap gap-2">
            <Button
              disabled={ids.length === 0}
              pending={busy}
              onClick={async () => {
                setBusy(true);
                setError(null);
                try {
                  const result = await api.decideRegistrations(ids, "approve");
                  after(`${count(result.decided, "account")} opened. The students are emailed that they can sign in.`);
                } catch (failure) {
                  setError(errorMessage(failure));
                } finally {
                  setBusy(false);
                }
              }}
            >
              <Check aria-hidden="true" className="size-4" />
              Approve {ids.length > 0 ? count(ids.length, "request") : ""}
            </Button>
            <Button
              variant="secondary"
              disabled={ids.length === 0}
              onClick={() =>
                ask({
                  title: `Reject ${count(ids.length, "request")}`,
                  explanation: "Say what is wrong so the students can correct it, e.g. the roll number does not match the University's records.",
                  confirm: "Reject",
                  tone: "danger",
                  run: (reason) => api.decideRegistrations(ids, "reject", reason),
                })
              }
            >
              <X aria-hidden="true" className="size-4" />
              Reject
            </Button>
          </div>
        )}
      </div>
      {done && (
        <div className="mb-4">
          <Notice tone="success">{done}</Notice>
        </div>
      )}
      {(error || list.error) && (
        <div className="mb-4">
          <Notice tone="error">{error ?? list.error}</Notice>
        </div>
      )}
      {!list.data && !list.error && <Loading />}
      {list.data && rows.length === 0 && (
        <EmptyState title={status === "pending" ? "Nothing waiting" : "None yet"}>
          {status === "pending" ? "Students' account requests appear here while registration is open." : "Decided requests appear here."}
        </EmptyState>
      )}
      {rows.length > 0 && (
        <>
          <p className="mb-2 text-sm text-muted">Check each against the University&apos;s records: the name, roll number, batch and section become the student&apos;s account.</p>
          <TableFrame label="Account requests" minWidth="min-w-[860px]">
            <thead>
              <tr>
                {status === "pending" && (
                  <th className={thClass}>
                    <input
                      type="checkbox"
                      aria-label="Choose all"
                      className="size-4"
                      checked={ids.length === rows.length}
                      onChange={(e) => setSelected(new Set(e.target.checked ? rows.map((row) => row.id) : []))}
                    />
                  </th>
                )}
                <th className={thClass}>Student</th>
                <th className={thClass}>Roll number</th>
                <th className={thClass}>Batch and section</th>
                <th className={thClass}>Phone</th>
                <th className={thClass}>{status === "pending" ? "Sent" : "Decided"}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  {status === "pending" && (
                    <td className={tdClass}>
                      <input type="checkbox" aria-label={`Choose ${row.name}`} className="size-4" checked={selected.has(row.id)} onChange={() => toggle(row.id)} />
                    </td>
                  )}
                  <td className={tdClass}>
                    <span className="font-semibold text-navy-900">{row.name}</span>
                    <span className="block text-xs text-muted">{row.email}</span>
                    {row.google_name && row.google_name !== row.name && <span className="block text-xs text-muted">Google name: {row.google_name}</span>}
                    {row.decision_reason && <span className="mt-1 block text-xs text-ink">Reason: {row.decision_reason}</span>}
                  </td>
                  <td className={`${tdClass} font-mono`}>{row.roll_no}</td>
                  <td className={tdClass}>
                    {row.department} · {row.batch}
                    <span className="block text-xs text-muted">{row.section ? `Section ${row.section}` : "No section given"}</span>
                  </td>
                  <td className={tdClass}>{row.phone ?? "Not given"}</td>
                  <td className={`${tdClass} whitespace-nowrap`}>{formatDateTime(row.decided_at ?? row.submitted_at)}</td>
                </tr>
              ))}
            </tbody>
          </TableFrame>
        </>
      )}
    </>
  );
}

// ---------- Team requests ----------

function Teams({ runs }: { runs: RunWindows[] }) {
  const [status, setStatus] = useState<TeamRequest["status"]>("submitted");
  const [run, setRun] = useState("");
  const list = useQuery(`team-requests-${status}-${run}`, () => api.teamRequests(status, run || undefined));
  const [done, setDone] = useState<string | null>(null);
  const after = (message: string) => {
    setDone(message);
    list.reload();
  };
  const { ask, dialog } = useReason(() => after("Not approved. The leader is told why and can ask again."));
  return (
    <>
      {dialog}
      <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-[1fr_1fr_2fr]">
        <Field id="team-request-status" label="Show">
          <Select id="team-request-status" value={status} onChange={(e) => setStatus(e.target.value as TeamRequest["status"])}>
            <option value="submitted">Waiting for a decision</option>
            <option value="open">Still being formed</option>
            <option value="approved">Approved</option>
            <option value="rejected">Not approved</option>
            <option value="withdrawn">Withdrawn</option>
          </Select>
        </Field>
        <Field id="team-request-run" label="Programme run">
          <Select id="team-request-run" value={run} onChange={(e) => setRun(e.target.value)}>
            <option value="">All</option>
            {runs.map((option) => (
              <option key={option.run_id} value={option.run_id}>
                {option.department} · {option.run}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      {done && (
        <div className="mb-4">
          <Notice tone="success">{done}</Notice>
        </div>
      )}
      {list.error && <Notice tone="error">{list.error}</Notice>}
      {!list.data && !list.error && <Loading />}
      {list.data && list.data.length === 0 && (
        <EmptyState title={status === "submitted" ? "Nothing waiting" : "None"}>
          {status === "submitted" ? "Teams appear here once every member has accepted and the leader has sent the request." : "No requests in this state."}
        </EmptyState>
      )}
      {list.data && list.data.length > 0 && (
        <ul className="grid gap-4 lg:grid-cols-2">
          {list.data.map((request) => (
            <li key={request.id}>
              <TeamRequestCard
                request={request}
                departmentId={runs.find((option) => option.run_id === request.run_id)?.department_id ?? null}
                onApproved={(team) => after(`Approved: team ${team} is created and its members are told.`)}
                onReject={() =>
                  ask({
                    title: "Don't approve this team",
                    explanation: "Say what to change, e.g. a member is in the wrong batch. The leader is told and can ask again.",
                    confirm: "Don't approve",
                    tone: "danger",
                    run: (reason) => api.rejectTeamRequest(request.id, reason),
                  })
                }
              />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function TeamRequestCard({
  request,
  departmentId,
  onApproved,
  onReject,
}: {
  request: TeamRequest;
  departmentId: number | null;
  onApproved: (code: string) => void;
  onReject: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // A Mini team may get its steering committee as it is created (the department's Mini steering committees only).
  const pickCommittee = request.status === "submitted" && request.programme === "mini" && departmentId !== null;
  const committees = useQuery(pickCommittee ? `steering-${departmentId}` : null, () => api.committees({ department: departmentId ?? undefined, programme: "mini" }));
  const steering = (committees.data ?? []).filter((committee) => committee.kind === "steering");
  const [committee, setCommittee] = useState("");
  const status = REQUEST_STATUS[request.status];
  return (
    <div className="h-full rounded-3xl bg-white p-5 ring-1 ring-line">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-bold uppercase tracking-wider text-brand-600">
          {request.department} · {request.run}
        </span>
        <Pill tone={status.tone}>{status.label}</Pill>
      </div>
      <p className="mt-2 font-semibold text-navy-900">{request.title || "No working title"}</p>
      <ul className="mt-3 space-y-1 text-sm">
        {request.members.map((member) => (
          <li key={member.id} className="flex flex-wrap justify-between gap-2">
            <span>
              {member.name}
              {member.is_leader && <span className="text-muted"> (leader)</span>}
            </span>
            <span className="font-mono text-muted">
              {member.roll_no ?? "No roll"}
              {member.department && ` · ${member.department}`}
              {!member.is_leader && member.status !== "accepted" && ` · ${member.status}`}
            </span>
          </li>
        ))}
      </ul>
      {request.size_exception_reason && <p className="mt-3 text-sm">Why this size: {request.size_exception_reason}</p>}
      {request.decision_reason && <p className="mt-3 text-sm">Reason: {request.decision_reason}</p>}
      <p className="mt-3 text-xs text-muted">
        {count(request.members.length, "student")}
        {request.submitted_at && ` · sent ${formatDateTime(request.submitted_at)}`}
        {request.team_code && ` · team ${request.team_code}`}
      </p>
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {pickCommittee && steering.length > 0 && (
        <div className="mt-4">
          <Field id={`committee-${request.id}`} label="Steering committee" optional hint="Left empty, the team gets the committee of the project idea it is allocated.">
            <Select id={`committee-${request.id}`} value={committee} onChange={(e) => setCommittee(e.target.value)}>
              <option value="">Not yet</option>
              {steering.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.name}
                  {option.domain ? ` (${option.domain})` : ""}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      )}
      {committees.error && (
        <div className="mt-3">
          <Notice tone="error">{committees.error}</Notice>
        </div>
      )}
      {request.status === "submitted" && (
        <div className="mt-4 flex flex-wrap gap-2">
          <Button
            size="sm"
            pending={busy}
            onClick={async () => {
              setBusy(true);
              setError(null);
              try {
                const approved = await api.approveTeamRequest(request.id, committee || undefined);
                onApproved(approved.team_code ?? "");
              } catch (failure) {
                setError(errorMessage(failure));
              } finally {
                setBusy(false);
              }
            }}
          >
            <Check aria-hidden="true" className="size-4" />
            Approve and create the team
          </Button>
          <Button size="sm" variant="secondary" onClick={onReject}>
            Don&apos;t approve
          </Button>
        </div>
      )}
      {request.team_id && (
        <Link href={`/staff/team/?id=${request.team_id}`} className="mt-3 inline-block text-sm font-semibold text-brand-600 hover:underline">
          Open team {request.team_code}
        </Link>
      )}
    </div>
  );
}

// ---------- Tracking ----------

const TRACK_STATE = {
  team: { label: "In a team", tone: "green" },
  request: { label: "In a request", tone: "sky" },
  none: { label: "No team", tone: "orange" },
} as const;

function Tracking({ runs, initial }: { runs: RunWindows[]; initial: string | null }) {
  const [run, setRun] = useState(runs.find((option) => option.run_id === initial)?.run_id ?? runs[0]?.run_id ?? "");
  const [show, setShow] = useState<"all" | "team" | "request" | "none">("all");
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const tracking = useQuery(run ? `tracking-${run}` : null, () => api.registrationTracking(run));
  if (runs.length === 0) return <EmptyState title="No programme runs">Create the batch&apos;s run on Programmes first.</EmptyState>;
  const data = tracking.data;
  const needle = search.trim().toLowerCase();
  const rows = (data?.students ?? []).filter(
    (row) => (show === "all" || row.state === show) && (!needle || row.name.toLowerCase().includes(needle) || (row.roll_no ?? "").toLowerCase().includes(needle)),
  );
  return (
    <>
      <div className="mb-6 grid grid-cols-1 items-end gap-3 sm:grid-cols-[2fr_1fr_1fr_auto]">
        <Field id="tracking-run" label="Programme run">
          <Select id="tracking-run" value={run} onChange={(e) => setRun(e.target.value)}>
            {runs.map((option) => (
              <option key={option.run_id} value={option.run_id}>
                {option.department} · {option.run}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="tracking-show" label="Show">
          <Select id="tracking-show" value={show} onChange={(e) => setShow(e.target.value as typeof show)}>
            <option value="all">Everyone</option>
            <option value="none">No team</option>
            <option value="request">In a request</option>
            <option value="team">In a team</option>
          </Select>
        </Field>
        <Field id="tracking-search" label="Find">
          <Input id="tracking-search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Name or roll number" />
        </Field>
        <Button
          variant="secondary"
          onClick={() => {
            setError(null);
            api.registrationTrackingXlsx(run).catch((failure: unknown) => setError(errorMessage(failure)));
          }}
        >
          <Download aria-hidden="true" className="size-4" />
          Excel
        </Button>
      </div>
      {(error || tracking.error) && (
        <div className="mb-4">
          <Notice tone="error">{error ?? tracking.error}</Notice>
        </div>
      )}
      {!data && !tracking.error && <Loading />}
      {data && (
        <>
          <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatTile label="Students in the batch" value={data.counts.students.toLocaleString("en-IN")} detail={`${data.counts.signed_in.toLocaleString("en-IN")} have signed in`} />
            <StatTile label="In a team" value={data.counts.in_team.toLocaleString("en-IN")} />
            <StatTile label="In a team request" value={data.counts.in_request.toLocaleString("en-IN")} detail={`${count(data.counts.requests_waiting, "request")} waiting for you`} />
            <StatTile label="No team yet" value={data.counts.no_team.toLocaleString("en-IN")} detail={`${count(data.counts.pending_accounts, "account request")} waiting`} />
          </div>
          {data.counts.no_team > 0 && (
            <Notice
              tone="warning"
              title={`${count(data.counts.no_team, "student")} without a team`}
              action={
                <ButtonLink href={`/staff/messages/?audience=run_no_team&run=${data.run.id}`} size="sm">
                  <Mail aria-hidden="true" className="size-4" />
                  Message them
                </ButtonLink>
              }
            >
              Neither in a team nor in a team request. Students who have not registered at all are not counted: compare with the class lists.
            </Notice>
          )}
          <div className="mt-6">
            {rows.length === 0 ? (
              <EmptyState title="No students here">Change Show or Find.</EmptyState>
            ) : (
              <TableFrame label="Students" minWidth="min-w-[760px]">
                <thead>
                  <tr>
                    <th className={thClass}>Student</th>
                    <th className={thClass}>Roll number</th>
                    <th className={thClass}>Section</th>
                    <th className={thClass}>Team</th>
                    <th className={thClass}>Signed in</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.id}>
                      <td className={tdClass}>
                        <Link href={`/staff/person/?id=${row.id}`} className="font-semibold text-navy-900 hover:underline">
                          {row.name}
                        </Link>
                      </td>
                      <td className={`${tdClass} font-mono`}>{row.roll_no ?? "None"}</td>
                      <td className={tdClass}>{row.section ?? "None"}</td>
                      <td className={tdClass}>
                        <Pill tone={TRACK_STATE[row.state].tone}>{TRACK_STATE[row.state].label}</Pill>
                        {(row.team ?? row.request) && <span className="ml-2 text-muted">{row.team ?? row.request}</span>}
                      </td>
                      <td className={tdClass}>{row.consented ? "Yes" : "Not yet"}</td>
                    </tr>
                  ))}
                </tbody>
              </TableFrame>
            )}
          </div>
        </>
      )}
    </>
  );
}
