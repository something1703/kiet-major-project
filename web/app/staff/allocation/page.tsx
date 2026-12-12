"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ArrowRight, Search } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill } from "@/components/ui/Page";
import { ApiError, api, errorMessage } from "@/lib/api/client";
import type { BankEntry, Team } from "@/lib/api/types";
import { PROGRAMMES } from "@/lib/bank";
import { useQuery } from "@/lib/use-query";

/**
 * The allocation board (ui-ux §5.6): teams without a project on the left, approved ideas with room on the right. Choose
 * one of each, then allocate; the server checks capacity, size, department and earlier titles and says what is wrong.
 */
export default function AllocationPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <Board />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function Board() {
  const preselected = useSearchParams().get("team");
  const [programme, setProgramme] = useState<"major" | "mini">("major");
  const [teamId, setTeamId] = useState<string | null>(preselected);
  const [entryId, setEntryId] = useState<string | null>(null);
  const [teamQuery, setTeamQuery] = useState("");
  const [entryQuery, setEntryQuery] = useState("");
  const single = useQuery(preselected ? `team-${preselected}` : null, () => api.team(preselected ?? ""));
  const effectiveProgramme = single.data?.programme ?? programme;
  const teams = useQuery(`unallocated-${effectiveProgramme}-${teamQuery}`, () =>
    api.teams({ programme: effectiveProgramme, unallocated: true, q: teamQuery || undefined, limit: 200 }),
  );
  const entries = useQuery(`approved-${effectiveProgramme}-${entryQuery}`, () =>
    api.bank({ programme: effectiveProgramme, status: "approved", q: entryQuery || undefined, limit: 100 }),
  );
  const teamList: Team[] = [...(single.data && !teams.data?.items.some((t) => t.id === single.data?.id) ? [single.data] : []), ...(teams.data?.items ?? [])];
  const team = teamList.find((item) => item.id === teamId) ?? null;
  const entryList = entries.data?.items ?? [];
  const entry = entryList.find((item) => item.id === entryId) ?? null;

  return (
    <>
      <PageHeader
        eyebrow="Projects"
        title="Allocation"
        description="Give each team an approved idea from the Project Bank. Choose a team, then an idea."
        actions={
          !preselected && (
            <div role="group" aria-label="Programme" className="flex gap-2">
              {(["major", "mini"] as const).map((key) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={programme === key}
                  onClick={() => {
                    setProgramme(key);
                    setTeamId(null);
                    setEntryId(null);
                  }}
                  className={`min-h-11 rounded-full px-5 text-sm font-semibold ${programme === key ? "bg-navy-900 text-white" : "bg-white text-navy-900 ring-1 ring-line"}`}
                >
                  {PROGRAMMES[key]}
                </button>
              ))}
            </div>
          )
        }
      />
      {team && entry && <Allocate key={`${team.id}-${entry.id}`} team={team} entry={entry} />}
      {!preselected && <Suggestions programme={programme} onAllocated={() => teams.reload()} />}
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Teams without a project" id="teams">
          <SearchBox id="team-q" label="Team code or student" onSearch={setTeamQuery} />
          {teams.loading && !teams.data && <Loading />}
          {teams.error && <Notice tone="error">{teams.error}</Notice>}
          {teams.data && teamList.length === 0 && <EmptyState title="Every team has a project">Teams still forming appear here.</EmptyState>}
          <ul className="mt-4 space-y-2" aria-label="Teams">
            {teamList.map((item) => (
              <li key={item.id}>
                <label className={`flex min-h-11 cursor-pointer items-start gap-3 rounded-2xl p-3 ring-1 transition ${teamId === item.id ? "bg-brand-50 ring-brand-500" : "bg-white ring-line hover:ring-navy-900/30"}`}>
                  <input type="radio" name="team" className="mt-1 size-4 accent-brand-600" checked={teamId === item.id} onChange={() => setTeamId(item.id)} />
                  <span className="min-w-0">
                    <span className="font-semibold text-navy-900">{item.code}</span>
                    {item.title && <span className="ml-2 text-xs text-muted">now: {item.title}</span>}
                    <span className="block text-sm text-ink">{item.members.map((member) => member.name).join(", ")}</span>
                    <span className="text-xs text-muted">
                      {item.members.length} student{item.members.length === 1 ? "" : "s"} · {item.department}
                    </span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title="Approved ideas" id="ideas">
          <SearchBox id="entry-q" label="Title, code or domain" onSearch={setEntryQuery} />
          {entries.loading && !entries.data && <Loading />}
          {entries.error && <Notice tone="error">{entries.error}</Notice>}
          {entries.data && entryList.length === 0 && <EmptyState title="No approved ideas">Approve ideas in the Project Bank first.</EmptyState>}
          <ul className="mt-4 space-y-2" aria-label="Ideas">
            {entryList.map((item: BankEntry) => {
              const full = item.taken >= item.max_teams;
              const elsewhere = team !== null && item.department_id !== team.department_id;
              return (
                <li key={item.id}>
                  <label
                    className={`flex min-h-11 cursor-pointer items-start gap-3 rounded-2xl p-3 ring-1 transition ${entryId === item.id ? "bg-brand-50 ring-brand-500" : "bg-white ring-line hover:ring-navy-900/30"} ${full ? "opacity-60" : ""}`}
                  >
                    <input type="radio" name="entry" className="mt-1 size-4 accent-brand-600" checked={entryId === item.id} onChange={() => setEntryId(item.id)} />
                    <span className="min-w-0 flex-1">
                      <span className="font-semibold text-ink">{item.title}</span>
                      <span className="block text-xs text-muted">
                        {item.code} · {item.domain}
                      </span>
                    </span>
                    <span className="flex shrink-0 flex-col items-end gap-1">
                      <Pill tone={full ? "red" : "green"}>
                        {item.taken}/{item.max_teams} taken
                      </Pill>
                      {elsewhere && <Pill tone="orange">{item.department}</Pill>}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        </Panel>
      </div>
    </>
  );
}

function SearchBox({ id, label, onSearch }: { id: string; label: string; onSearch: (value: string) => void }) {
  const [typed, setTyped] = useState("");
  return (
    <form
      role="search"
      className="flex items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        onSearch(typed.trim());
      }}
    >
      <Field id={id} label={label} className="flex-1">
        <div className="relative">
          <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input id={id} type="search" value={typed} onChange={(event) => setTyped(event.target.value)} className="pl-10" />
        </div>
      </Field>
      <Button type="submit" variant="dark" size="sm">
        Search
      </Button>
    </form>
  );
}

/** The chosen pair, with what the server needs to know: a supervisor, a reason (changing a project), a justification. */
function Allocate({ team, entry }: { team: Team; entry: BankEntry }) {
  const router = useRouter();
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [supervisor, setSupervisor] = useState("");
  const [reason, setReason] = useState("");
  const [justification, setJustification] = useState("");
  const [askJustification, setAskJustification] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const faculty = useQuery(search.length >= 2 ? `faculty-${search}` : null, () => api.facultyChoices(search));
  const changing = Boolean(team.bank_entry_id);
  const needsSupervisor = team.programme === "major" && !team.mentors.some((mentor) => mentor.kind === "supervisor");

  async function allocate(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      const saved = await api.allocate(team.id, {
        bank_entry_id: entry.id,
        supervisor_id: supervisor || null,
        ...(changing ? { reason: reason.trim() } : {}),
        ...(askJustification ? { justification: justification.trim() } : {}),
      });
      router.push(`/staff/team/?id=${saved.id}`);
    } catch (failure) {
      if (failure instanceof ApiError && failure.code === "similar") setAskJustification(true);
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <Panel title="Allocate" id="allocate" className="mb-6">
      <form onSubmit={allocate} className="space-y-4">
        <p className="flex flex-wrap items-center gap-2 text-sm">
          <Link href={`/staff/team/?id=${team.id}`} className="font-semibold text-navy-900 hover:underline">
            {team.code}
          </Link>
          <ArrowRight aria-hidden="true" className="size-4 text-muted" />
          <span className="font-semibold text-ink">{entry.title}</span>
          <span className="text-muted">({entry.code})</span>
        </p>
        {needsSupervisor && (
          <div className="grid gap-3 sm:grid-cols-[1fr_1fr]">
            <div className="flex items-end gap-2">
              <Field id="alloc-search" label="Supervisor" optional className="flex-1">
                <Input
                  id="alloc-search"
                  type="search"
                  value={typed}
                  placeholder="Find by name"
                  onChange={(event) => setTyped(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      setSearch(typed.trim());
                    }
                  }}
                />
              </Field>
              <Button size="sm" variant="dark" onClick={() => setSearch(typed.trim())} disabled={typed.trim().length < 2}>
                Find
              </Button>
            </div>
            {faculty.data && (
              <Field id="alloc-supervisor" label="Choose">
                <Select id="alloc-supervisor" value={supervisor} onChange={(event) => setSupervisor(event.target.value)}>
                  <option value="">Assign later</option>
                  {faculty.data.map((person) => (
                    <option key={person.id} value={person.id}>
                      {person.name} {person.department ? `(${person.department})` : ""}
                      {person.employee_no ? ` · staff no. ${person.employee_no}` : ""}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
          </div>
        )}
        {changing && (
          <Field id="alloc-reason" label="Why the project changes" hint="The team already has a project. At least 10 characters, kept in the log.">
            <Input id="alloc-reason" required minLength={10} value={reason} onChange={(event) => setReason(event.target.value)} aria-describedby="alloc-reason-hint" />
          </Field>
        )}
        {askJustification && (
          <Field id="alloc-justification" label="Academic justification" hint="Earlier teams had a title like this. What is new? At least 30 characters.">
            <Textarea id="alloc-justification" required minLength={30} value={justification} onChange={(event) => setJustification(event.target.value)} aria-describedby="alloc-justification-hint" />
          </Field>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        <Button type="submit" pending={pending}>
          Allocate
        </Button>
      </form>
    </Panel>
  );
}

/** Suggested from teams' preferences (only while the department takes them): accept each with one click. */
function Suggestions({ programme, onAllocated }: { programme: "major" | "mini"; onAllocated: () => void }) {
  const runs = useQuery("programme-runs", () => api.programmeRuns());
  const [runId, setRunId] = useState("");
  const suggestions = useQuery(runId ? `suggest-${runId}` : null, () => api.suggestions(runId));
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const live = (runs.data ?? []).filter((run) => run.programme === programme && run.status !== "closed");
  if (live.length === 0) return null;
  return (
    <Panel title="Suggested from preferences" id="suggestions" className="mb-6" description="Teams that ranked ideas, first come first served, each with its best-ranked idea that has room. Nothing is allocated until you accept it.">
      <Field id="suggest-run" label="Programme run" className="max-w-md">
        <Select id="suggest-run" value={runId} onChange={(event) => setRunId(event.target.value)}>
          <option value="">Choose</option>
          {live.map((run) => (
            <option key={run.id} value={run.id}>
              {run.batch} · {PROGRAMMES[run.programme]}
            </option>
          ))}
        </Select>
      </Field>
      {message && (
        <div className="mt-3">
          <Notice tone="success">{message}</Notice>
        </div>
      )}
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {suggestions.data && suggestions.data.length === 0 && <p className="mt-3 text-sm text-muted">No team of this run has ranked ideas yet.</p>}
      {suggestions.data && suggestions.data.length > 0 && (
        <ul className="mt-4 divide-y divide-line">
          {suggestions.data.map((suggestion) => (
            <li key={suggestion.team_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <span className="text-sm">
                <span className="font-semibold text-navy-900">{suggestion.team_code}</span>{" "}
                {suggestion.code ? (
                  <>
                    → {suggestion.title} <span className="text-muted">({suggestion.code}, their choice {suggestion.rank})</span>
                  </>
                ) : (
                  <span className="text-muted">none of their choices has room</span>
                )}
              </span>
              {suggestion.bank_entry_id && (
                <Button
                  size="sm"
                  onClick={async () => {
                    setError(null);
                    try {
                      await api.allocate(suggestion.team_id, { bank_entry_id: suggestion.bank_entry_id as string });
                      setMessage(`${suggestion.team_code} allocated ${suggestion.code}.`);
                      suggestions.reload();
                      onAllocated();
                    } catch (failure) {
                      setError(errorMessage(failure));
                    }
                  }}
                >
                  Allocate
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
