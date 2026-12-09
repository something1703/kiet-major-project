"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Plus, Search, X } from "lucide-react";
import { GroupName } from "@/components/GroupName";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { EligibleStudent, RoleName, Team } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES } from "@/lib/bank";
import { count } from "@/lib/format";
import { TEAM_STATUS } from "@/lib/teams";
import { useQuery } from "@/lib/use-query";

const FORMERS: RoleName[] = ["super_admin", "dept_admin", "project_coordinator"];
const MENTORS: RoleName[] = ["mentor", "committee_member"];
const PAGE = 50;

/** Teams (Phase 2 step 4): every team the reader may see, and forming new ones. */
export default function TeamsPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Teams />
      </AppShell>
    </SignedIn>
  );
}

function Teams() {
  const me = useMe();
  const former = me.person.roles.some((role) => FORMERS.includes(role.role));
  const mentor = me.person.roles.some((role) => MENTORS.includes(role.role));
  const [typed, setTyped] = useState("");
  // "?view=mine" (from reminders and the home page) opens the teams the reader mentors.
  const [filters, setFilters] = useState(() => ({
    q: "",
    programme: "",
    status: "",
    view: typeof window !== "undefined" && new URLSearchParams(window.location.search).get("view") === "mine" ? "mine" : "all",
  }));
  const [page, setPage] = useState(0);
  const [forming, setForming] = useState(false);
  const request = {
    q: filters.q || undefined,
    programme: filters.programme || undefined,
    status: filters.status || undefined,
    unallocated: filters.view === "unallocated",
    mine: filters.view === "mine",
    limit: PAGE,
    offset: page * PAGE,
  };
  const teams = useQuery(JSON.stringify(request), () => api.teams(request));
  const change = (next: Partial<typeof filters>) => {
    setFilters((current) => ({ ...current, ...next }));
    setPage(0);
  };
  const total = teams.data?.total ?? 0;
  // Search as you type, a moment after the last key.
  useEffect(() => {
    const next = typed.trim();
    if (next === filters.q) return;
    const timer = window.setTimeout(() => change({ q: next }), 350);
    return () => window.clearTimeout(timer);
  }, [typed]); // eslint-disable-line react-hooks/exhaustive-deps
  const filtered = Boolean(filters.q || filters.programme || filters.status);
  return (
    <>
      <PageHeader
        eyebrow="Projects"
        title="Teams"
        description="Every team with its project, members and mentor. Open a team to see its marks and work."
        actions={
          former && (
            <Button onClick={() => setForming((open) => !open)} variant={forming ? "secondary" : "primary"}>
              {forming ? <X aria-hidden="true" className="size-4" /> : <Plus aria-hidden="true" className="size-4" />}
              {forming ? "Close" : "Form a team"}
            </Button>
          )
        }
      />
      {forming && <FormTeam onFormed={teams.reload} />}

      <div role="group" aria-label="Which teams" className="mb-5 flex flex-wrap gap-2">
        {[
          { key: "all", label: "All teams" },
          { key: "unallocated", label: "Without a project" },
          ...(mentor ? [{ key: "mine", label: "Teams you mentor" }] : []),
        ].map(({ key, label }) => (
          <button
            key={key}
            type="button"
            aria-pressed={filters.view === key}
            onClick={() => change({ view: key })}
            className={`min-h-11 rounded-full px-5 text-sm font-semibold transition ${filters.view === key ? "bg-navy-900 text-white" : "bg-white text-navy-900 ring-1 ring-line hover:ring-navy-900/30"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <form
        role="search"
        className="mb-6 grid items-end gap-3 rounded-3xl bg-white p-4 ring-1 ring-line sm:p-5 md:grid-cols-[1fr_auto_auto]"
        onSubmit={(event) => {
          event.preventDefault();
          change({ q: typed.trim() });
        }}
      >
        <Field id="teams-q" label="Search">
          <div className="relative">
            <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <Input
              id="teams-q"
              type="search"
              value={typed}
              placeholder="Team code (MJ26-IT-001), title, student name or roll number"
              onChange={(event) => setTyped(event.target.value)}
              className="pl-10"
            />
          </div>
        </Field>
        <Field id="teams-programme" label="Programme">
          <Select id="teams-programme" value={filters.programme} onChange={(event) => change({ programme: event.target.value })}>
            <option value="">Both</option>
            <option value="major">Major</option>
            <option value="mini">Mini</option>
          </Select>
        </Field>
        <Field id="teams-status" label="Status">
          <Select id="teams-status" value={filters.status} onChange={(event) => change({ status: event.target.value })}>
            <option value="">Any</option>
            {Object.entries(TEAM_STATUS).map(([key, { label }]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
      </form>

      <div aria-live="polite">
        {teams.error && <Notice tone="error">{teams.error}</Notice>}
        {teams.loading && !teams.data && <Loading />}
        {teams.data && (
          <>
            <p className="mb-3 flex flex-wrap items-center gap-3 text-sm font-semibold text-muted">
              {count(total, "team")}
              {filtered && (
                <button
                  type="button"
                  className="text-brand-600 hover:underline"
                  onClick={() => {
                    setTyped("");
                    change({ q: "", programme: "", status: "" });
                  }}
                >
                  Clear search
                </button>
              )}
            </p>
            {teams.data.items.length === 0 ? (
              <EmptyState title={filtered ? "No team matches" : "No teams here"}>
                {filtered ? "Try fewer words, or clear the search." : former ? "Form the first team with the button above." : "Teams your department forms appear here."}
              </EmptyState>
            ) : (
              <TeamTable teams={teams.data.items} />
            )}
            {total > PAGE && (
              <nav aria-label="Pages" className="mt-5 flex items-center gap-3 text-sm">
                <Button size="sm" variant="secondary" disabled={page === 0} onClick={() => setPage((n) => n - 1)}>
                  Previous
                </Button>
                <span className="tabular text-muted">
                  {page * PAGE + 1}–{Math.min(total, (page + 1) * PAGE)} of {total}
                </span>
                <Button size="sm" variant="secondary" disabled={(page + 1) * PAGE >= total} onClick={() => setPage((n) => n + 1)}>
                  Next
                </Button>
              </nav>
            )}
          </>
        )}
      </div>
    </>
  );
}

function TeamTable({ teams }: { teams: Team[] }) {
  return (
    <>
      <div className="hidden md:block">
        <TableFrame label="Teams" minWidth="min-w-[820px]">
          <thead>
            <tr>
              <th scope="col" className={thClass}>Team</th>
              <th scope="col" className={thClass}>Members</th>
              <th scope="col" className={thClass}>Mentor</th>
              <th scope="col" className={thClass}>Status</th>
            </tr>
          </thead>
          <tbody>
            {teams.map((team) => (
              <tr key={team.id} className="hover:bg-surface/60">
                <td className={`${tdClass} max-w-sm`}>
                  <Link href={`/staff/team/?id=${team.id}`} className="group block">
                    <GroupName code={team.code} />
                    <span className="block text-sm text-ink underline-offset-4 group-hover:underline">{team.title || <span className="text-muted">No project yet</span>}</span>
                  </Link>
                  <span className="text-xs text-muted">
                    {PROGRAMMES[team.programme]} · {team.department}
                  </span>
                </td>
                <td className={`${tdClass} text-sm`}>
                  <Members members={team.members} />
                </td>
                <td className={`${tdClass} text-sm`}>{team.mentors.find((mentor) => mentor.kind === "supervisor")?.name ?? team.committee ?? <span className="text-muted">None yet</span>}</td>
                <td className={tdClass}>
                  <span className="flex flex-wrap gap-1">
                    <Pill tone={TEAM_STATUS[team.status].tone}>{TEAM_STATUS[team.status].label}</Pill>
                    {team.interdisciplinary_type && <Pill tone={team.interdisciplinary_confirmed ? "green" : "orange"}>Interdisciplinary</Pill>}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </TableFrame>
      </div>
      <ul className="space-y-3 md:hidden">
        {teams.map((team) => (
          <li key={team.id}>
            <Link href={`/staff/team/?id=${team.id}`} className="block rounded-2xl bg-white p-4 ring-1 ring-line">
              <span className="flex items-center justify-between gap-3">
                <GroupName code={team.code} />
                <Pill tone={TEAM_STATUS[team.status].tone}>{TEAM_STATUS[team.status].label}</Pill>
              </span>
              <span className="mt-1 block text-sm text-ink">{team.title || "No project yet"}</span>
              <span className="mt-1 block text-xs text-muted">{team.members.map((member) => member.name).join(", ")}</span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}

/** The leader first, then the others, so the list reads at a glance. */
function Members({ members }: { members: Team["members"] }) {
  const leader = members.find((member) => member.role === "leader");
  const others = members.filter((member) => member !== leader);
  return (
    <>
      {leader && (
        <span className="block font-semibold text-ink">
          {leader.name} <span className="text-xs font-normal text-muted">leader</span>
        </span>
      )}
      {others.length > 0 && <span className="block text-muted">{others.map((member) => member.name).join(", ")}</span>}
    </>
  );
}

/** Form a team: choose the run, find its students (any department of that admission year), pick a leader. */
function FormTeam({ onFormed }: { onFormed: () => void }) {
  const router = useRouter();
  const runs = useQuery("programme-runs", () => api.programmeRuns());
  const [runId, setRunId] = useState("");
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [chosen, setChosen] = useState<EligibleStudent[]>([]);
  const [leader, setLeader] = useState("");
  const [committee, setCommittee] = useState("");
  const [sizeReason, setSizeReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = runs.data?.find((item) => item.id === runId);
  const committees = useQuery(run?.programme === "mini" ? `committees-${run.department_id}` : null, () => api.committees({ department: run?.department_id, programme: "mini" }));
  const found = useQuery(runId && search.length >= 2 ? `eligible-${runId}-${search}` : null, () => api.eligibleStudents(runId, search));
  const live = (runs.data ?? []).filter((item) => item.status !== "closed");
  const needsSize = run?.programme === "mini" && run.team_preferred !== null && chosen.length > run.team_preferred;
  // A team belongs to its leader's department (C25): the leader is one of the run's department's students.
  const fromRunDepartment = (student: EligibleStudent) => student.department === run?.department;
  const leaderId = leader || chosen.find(fromRunDepartment)?.id || "";

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      const team = await api.createTeam({
        programme_run_id: runId,
        members: chosen.map((student) => student.id),
        leader_id: leaderId || null,
        committee_id: committee || null,
        size_exception_reason: needsSize ? sizeReason.trim() : null,
      });
      onFormed();
      router.push(`/staff/team/?id=${team.id}`);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <Panel title="Form a team" id="form-team" className="mb-8" description="Students of the run's batch who are not in a team of that programme yet, from any department.">
      <form onSubmit={submit} className="space-y-5">
        <Field id="team-run" label="Programme run">
          <Select
            id="team-run"
            required
            value={runId}
            onChange={(event) => {
              setRunId(event.target.value);
              setChosen([]);
              setLeader("");
              setCommittee("");
            }}
          >
            <option value="" disabled>
              Choose the batch and programme
            </option>
            {live.map((item) => (
              <option key={item.id} value={item.id}>
                {item.batch} · {PROGRAMMES[item.programme]} ({item.team_min}–{item.team_max} students)
              </option>
            ))}
          </Select>
        </Field>
        {run && (
          <>
            <div className="flex items-end gap-2">
              <Field id="team-search" label="Find students" className="flex-1">
                <Input
                  id="team-search"
                  type="search"
                  value={typed}
                  placeholder="Name or roll number"
                  onChange={(event) => setTyped(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      setSearch(typed.trim());
                    }
                  }}
                />
              </Field>
              <Button variant="dark" onClick={() => setSearch(typed.trim())} disabled={typed.trim().length < 2}>
                Find
              </Button>
            </div>
            {found.data && (
              <ul className="divide-y divide-line rounded-2xl bg-surface ring-1 ring-line">
                {found.data.filter((student) => !chosen.some((item) => item.id === student.id)).length === 0 && (
                  <li className="px-4 py-3 text-sm text-muted">No one else of this batch without a team matches.</li>
                )}
                {found.data
                  .filter((student) => !chosen.some((item) => item.id === student.id))
                  .map((student) => (
                    <li key={student.id}>
                      <button
                        type="button"
                        disabled={chosen.length >= run.team_max}
                        onClick={() => setChosen((current) => [...current, student])}
                        className="flex min-h-11 w-full items-center justify-between gap-3 px-4 py-2 text-left text-sm hover:bg-white disabled:opacity-50"
                      >
                        <span>
                          <span className="font-semibold text-ink">{student.name}</span>
                          <span className="ml-2 text-muted">{[student.roll_no, student.department, student.section && `Section ${student.section}`].filter(Boolean).join(" · ")}</span>
                        </span>
                        <span className="inline-flex items-center gap-1 font-semibold text-brand-600">
                          <Plus aria-hidden="true" className="size-4" /> Add
                        </span>
                      </button>
                    </li>
                  ))}
              </ul>
            )}
            {chosen.length > 0 && (
              <fieldset>
                <legend className="mb-2 text-sm font-semibold text-navy-900">
                  Members ({chosen.length} of {run.team_min}–{run.team_max}) · choose the leader
                </legend>
                <p className="mb-3 text-sm text-muted">
                  The team belongs to its leader&apos;s department, so the leader is a {run.department} student.
                  {!chosen.some(fromRunDepartment) && " Add at least one."}
                </p>
                <ul className="space-y-2">
                  {chosen.map((student, index) => (
                    <li key={student.id} className="flex items-center justify-between gap-3 rounded-2xl bg-white px-4 py-2 ring-1 ring-line">
                      <label className="flex min-h-11 items-center gap-3 text-sm">
                        <input
                          type="radio"
                          name="leader"
                          className="size-4 accent-brand-600"
                          checked={leaderId === student.id}
                          disabled={!fromRunDepartment(student)}
                          onChange={() => setLeader(student.id)}
                        />
                        <span className="font-semibold text-ink">{student.name}</span>
                        <span className="text-muted">{student.roll_no}</span>
                        {student.department && <span className="text-muted">{student.department}</span>}
                        {leaderId === student.id && <Pill tone="orange">Leader</Pill>}
                      </label>
                      <Button
                        size="sm"
                        variant="ghost"
                        aria-label={`Remove ${student.name}`}
                        onClick={() => {
                          setChosen((current) => current.filter((_, position) => position !== index));
                          if (leader === student.id) setLeader("");
                        }}
                      >
                        <X aria-hidden="true" className="size-4" />
                      </Button>
                    </li>
                  ))}
                </ul>
              </fieldset>
            )}
            {run.programme === "mini" && (
              <Field id="team-committee" label="Steering committee" optional>
                <Select id="team-committee" value={committee} onChange={(event) => setCommittee(event.target.value)}>
                  <option value="">Choose later</option>
                  {committees.data
                    ?.filter((item) => item.kind === "steering")
                    .map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                        {item.domain ? ` (${item.domain})` : ""}
                      </option>
                    ))}
                </Select>
              </Field>
            )}
            {needsSize && (
              <Field id="team-size-reason" label="Why a larger team" hint={`Mini Project teams are ${run.team_preferred} students; more only in special cases.`}>
                <Input id="team-size-reason" required minLength={10} value={sizeReason} onChange={(event) => setSizeReason(event.target.value)} aria-describedby="team-size-reason-hint" />
              </Field>
            )}
          </>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        <Button type="submit" pending={pending} disabled={!run || chosen.length === 0}>
          Form team
        </Button>
      </form>
    </Panel>
  );
}
