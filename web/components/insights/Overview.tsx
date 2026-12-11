"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowRight, Building2, CalendarDays, ClipboardCheck, GraduationCap, Lightbulb, UserCheck, UserPlus, Users, UsersRound, type LucideIcon } from "lucide-react";
import { BarList, ChartPanel, Columns, SERIES, StackedBars, fmt, pct } from "@/components/charts/Charts";
import { Loading, Notice } from "@/components/ui/Notice";
import { Panel, Pill } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { EventKind, Insights, Overview as OverviewData, OverviewPhase, RoleName } from "@/lib/api/types";
import { STATUS as BANK_STATUS } from "@/lib/bank";
import { EVENT_KINDS } from "@/lib/events";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const TEAM_SERIES = [
  { key: "forming", label: "Forming" },
  { key: "active", label: "Active" },
  { key: "completed", label: "Completed" },
  { key: "withdrawn", label: "Withdrawn" },
];
// Marking states: grey for "not started" so the eye goes to the work done.
const MARKING_SERIES = [
  { key: "submitted", label: "Sheet submitted", color: SERIES[2] },
  { key: "started", label: "Marks started", color: SERIES[3] },
  { key: "waiting", label: "Not started", color: "#cbd5e1" },
];
const PROPOSAL_WORDS: Record<string, string> = {
  none: "Not started",
  draft: "Draft",
  submitted: "With the reviewers",
  returned: "Returned to the team",
  supervisor_approved: "Supervisor approved",
  approved: "Approved",
  rejected: "Rejected",
};
const ROLE_WORDS: Record<RoleName, string> = {
  super_admin: "Super admins",
  dean: "Deans",
  dept_admin: "Department admins",
  project_coordinator: "Project coordinators",
  class_coordinator: "Class coordinators",
  mentor: "Mentors",
  committee_member: "Committee members",
  judge: "Judges",
  external_examiner: "External examiners",
};
const PHASE_STATE = {
  open: { label: "Marking open", tone: "green" },
  closed: { label: "Marking closed", tone: "navy" },
  published: { label: "Published", tone: "sky" },
} as const;
const bankLabel = (status: string) => BANK_STATUS[status as keyof typeof BANK_STATUS]?.label ?? status;
const monthName = (month: string) => new Date(`${month}-01T00:00:00`).toLocaleDateString("en-IN", { month: "short", year: "2-digit" });

/**
 * The staff home page's dashboard (docs/plan/05 §"Insights"): the University for a super admin, or one department.
 * Every number is counted from the records as they are now; nothing is estimated, and marks themselves are never shown here.
 */
export function Overview({ department }: { department?: number }) {
  const key = department ?? "all";
  const overview = useQuery(`overview-${key}`, () => api.insightsOverview(department));
  const board = useQuery(`insights-${key}`, () => api.insights(department));
  const error = overview.error ?? board.error;
  if (error) return <Notice tone="error">{error}</Notice>;
  if (!overview.data || !board.data) return <Loading label="Counting" />;
  return <Dashboard data={overview.data} board={board.data} university={department === undefined} />;
}

function Dashboard({ data, board, university }: { data: OverviewData; board: Insights; university: boolean }) {
  const head = board.headline;
  const people = data.people;
  const roles = Object.fromEntries(people.roles.map((row) => [row.role, row.people])) as Record<RoleName, number>;
  const live = (row: { forming: number; active: number }) => row.forming + row.active;
  const major = data.programmes.find((row) => row.programme === "major");
  const mini = data.programmes.find((row) => row.programme === "mini");
  const staffRoles = people.roles.filter((row) => row.people > 0);
  const thisMonth = new Date().toISOString().slice(0, 7);
  const bankTotal = data.bank.reduce((sum, row) => sum + row.count, 0);
  const projectRows = [
    { label: "A Project Bank idea", value: data.projects.from_bank },
    { label: "The team's own title", value: data.projects.own_title },
    { label: "No title yet", value: data.projects.untitled },
  ];

  return (
    <div className="space-y-8">
      <section aria-labelledby="at-a-glance">
        <h2 id="at-a-glance" className="sr-only">
          At a glance
        </h2>
        <ul className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Tile Icon={GraduationCap} label="Students" value={fmt(people.students)} detail={`${pct(head.in_team, head.students)} in a team`} href="/staff/people/" />
          <Tile Icon={Users} label="Faculty" value={fmt(people.faculty)} detail={people.external ? `and ${fmt(people.external)} external` : `${fmt(roles.mentor ?? 0)} mentoring`} href="/staff/people/" />
          <Tile
            Icon={UsersRound}
            label="Teams working"
            value={fmt(head.live_teams)}
            detail={`Major ${fmt(major ? live(major) : 0)} · Mini ${fmt(mini ? live(mini) : 0)}`}
            href="/staff/teams/"
          />
          <Tile
            Icon={Building2}
            label={university ? "Departments" : "Batches"}
            value={fmt(university ? data.structure.departments : data.structure.batches)}
            detail={`${fmt(data.structure.sections)} sections · ${fmt(data.structure.runs)} runs`}
            href="/staff/programmes/"
          />
          <Tile
            Icon={UserCheck}
            label="Mentors"
            value={fmt(head.mentors)}
            detail={
              head.without_supervisor
                ? `${fmt(head.without_supervisor)} ${head.without_supervisor === 1 ? "team" : "teams"} without a supervisor${head.without_supervisor_codes?.length ? `: ${head.without_supervisor_codes.join(", ")}` : ""}`
                : "Every team supervised"
            }
            href="/staff/allocation/"
          />
          <Tile Icon={ClipboardCheck} label="Judges" value={fmt(roles.judge ?? 0)} detail={`${fmt(roles.external_examiner ?? 0)} external examiners`} href="/staff/assessment/" />
          <Tile
            Icon={UserPlus}
            label="Registration"
            value={fmt(data.registration.pending_accounts + data.registration.team_requests_waiting)}
            detail={`${fmt(data.registration.pending_accounts)} accounts · ${fmt(data.registration.team_requests_waiting)} teams waiting`}
            href="/staff/registration/?tab=accounts"
          />
          <Tile Icon={CalendarDays} label="Events, next 30 days" value={fmt(head.upcoming_events)} detail="Published" href="/staff/events/" />
        </ul>
      </section>

      <Assessment phases={data.assessment} />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {university && people.by_department.length > 0 && (
          <ChartPanel
            title="People by department"
            id="people-by-department"
            description="Active students and faculty in each department."
            table={{ head: ["Department", "Students", "Faculty"], rows: people.by_department.map((r) => [r.label, r.students, r.faculty]) }}
          >
            <StackedBars
              rows={people.by_department.map((r) => ({ label: r.label, values: { students: r.students, faculty: r.faculty } }))}
              series={[
                { key: "students", label: "Students" },
                { key: "faculty", label: "Faculty" },
              ]}
            />
          </ChartPanel>
        )}

        <ChartPanel
          title="Students placed in a team"
          id="placement"
          description={university ? "Share of each department's active students in a forming or active team." : "Share of each batch's active students in a forming or active team."}
          table={{ head: [university ? "Department" : "Batch", "Students", "In a team", "Share"], rows: board.placement.map((r) => [r.label, r.students, r.in_team, pct(r.in_team, r.students)]) }}
        >
          {board.placement.length ? (
            <BarList
              rows={board.placement.map((r) => ({ label: r.label, value: r.students ? r.in_team / r.students : 0, tip: [{ label: "in a team", value: `${fmt(r.in_team)} of ${fmt(r.students)}` }] }))}
              max={1}
              format={(v) => `${Math.round(v * 100)}%`}
              tipLabel="placed"
            />
          ) : (
            <Empty>No students yet.</Empty>
          )}
        </ChartPanel>

        <ChartPanel
          title={university ? "Teams by department" : "Teams by programme"}
          id="teams-by-status"
          description="Every team, by where it stands."
          table={{
            head: [university ? "Department" : "Programme", ...TEAM_SERIES.map((s) => s.label), "In all"],
            rows: board.teams_by_status.map((r) => [r.label, r.forming, r.active, r.completed, r.withdrawn, r.forming + r.active + r.completed + r.withdrawn]),
          }}
        >
          {board.teams_by_status.length ? (
            <StackedBars
              rows={board.teams_by_status.map((r) => ({ label: r.label, values: { forming: r.forming, active: r.active, completed: r.completed, withdrawn: r.withdrawn } }))}
              series={TEAM_SERIES}
            />
          ) : (
            <Empty>No teams yet.</Empty>
          )}
        </ChartPanel>

        {university && (
          <ChartPanel
            title="Major and Mini Projects"
            id="programmes"
            description="Teams in each programme, by where they stand."
            table={{
              head: ["Programme", ...TEAM_SERIES.map((s) => s.label), "In all"],
              rows: data.programmes.map((r) => [r.label, r.forming, r.active, r.completed, r.withdrawn, r.forming + r.active + r.completed + r.withdrawn]),
            }}
          >
            <StackedBars
              rows={data.programmes.map((r) => ({ label: r.label, values: { forming: r.forming, active: r.active, completed: r.completed, withdrawn: r.withdrawn } }))}
              series={TEAM_SERIES}
            />
          </ChartPanel>
        )}

        <ChartPanel
          title="Staff by role"
          id="roles"
          description="People holding each role now (someone with two roles counts in both)."
          table={{ head: ["Role", "People"], rows: people.roles.map((r) => [ROLE_WORDS[r.role] ?? r.role, r.people]) }}
        >
          {staffRoles.length ? <BarList rows={staffRoles.map((r) => ({ label: ROLE_WORDS[r.role] ?? r.role, value: r.people }))} tipLabel="people" /> : <Empty>No roles given yet.</Empty>}
        </ChartPanel>

        <ChartPanel
          title="Team projects"
          id="projects"
          description="Where each working team's project comes from."
          table={{ head: ["Project", "Teams"], rows: projectRows.map((r) => [r.label, r.value]) }}
        >
          {head.live_teams ? <BarList rows={projectRows} tipLabel="teams" /> : <Empty>No working teams yet.</Empty>}
        </ChartPanel>

        <ChartPanel
          title="Project Bank"
          id="bank"
          description="Ideas in the Project Bank by status, drafts included."
          table={{ head: ["Status", "Ideas"], rows: data.bank.map((r) => [bankLabel(r.status), r.count]) }}
        >
          {bankTotal ? (
            <BarList rows={data.bank.map((r) => ({ label: bankLabel(r.status), value: r.count }))} tipLabel="ideas" />
          ) : (
            <div className="space-y-2 text-sm text-muted">
              <p className="font-semibold text-ink">No ideas in the Project Bank yet.</p>
              <p>
                {data.projects.own_title
                  ? `Teams are working on their own titles (${fmt(data.projects.own_title)} teams), so nothing has gone through the bank. `
                  : ""}
                Faculty propose ideas on Project Bank, or a coordinator imports a list under Imports.
              </p>
              <More href="/staff/bank/">Open the Project Bank</More>
            </div>
          )}
        </ChartPanel>

        <ChartPanel
          title="Proposals"
          id="proposals"
          description="Each working team's latest proposal."
          table={{ head: ["Status", "Teams"], rows: board.proposals.map((r) => [PROPOSAL_WORDS[r.status] ?? r.status, r.count]) }}
        >
          <BarList rows={board.proposals.map((r) => ({ label: PROPOSAL_WORDS[r.status] ?? r.status, value: r.count }))} tipLabel="teams" />
        </ChartPanel>

        <ChartPanel
          title="Mentor load"
          id="mentor-load"
          description={`How many working teams each of ${fmt(head.mentors)} current mentors has (supervisor or co-supervisor).`}
          table={{ head: ["Teams per mentor", "Mentors"], rows: board.mentor_load.map((r) => [r.teams, r.mentors]) }}
        >
          <Columns points={board.mentor_load.map((r) => ({ label: r.teams, value: r.mentors, title: `${r.teams} team${r.teams === "1" ? "" : "s"} each`, tip: [] }))} height={150} />
          <p className="mt-2 text-xs text-muted">Teams per mentor, along the bottom; mentors, up the side.</p>
        </ChartPanel>

        <ChartPanel
          title="Events by month"
          id="events"
          description="Published events, five months back to two ahead. Hover a month for its attendance."
          table={{
            head: ["Month", "Events", "Present", "Absent", "On leave", "Attendance"],
            rows: board.events.map((r) => [monthName(r.month), r.events, r.present, r.absent, r.leave ?? 0, pct(r.present, r.present + r.absent + (r.leave ?? 0))]),
          }}
        >
          <Columns
            highlight={monthName(thisMonth)}
            points={board.events.map((r) => {
              const marked = r.present + r.absent + (r.leave ?? 0);
              return {
                label: monthName(r.month),
                value: r.events,
                tip: marked ? [{ label: "attendance", value: `${pct(r.present, marked)} (${fmt(r.present)} of ${fmt(marked)})` }] : [],
              };
            })}
            height={150}
          />
        </ChartPanel>
      </div>

      <div>
        <Panel title="Coming up" id="coming-up" actions={<More href="/staff/events/">All events</More>}>
          {data.coming_up.length === 0 ? (
            <Empty>No published events ahead.</Empty>
          ) : (
            <ul className="divide-y divide-line">
              {data.coming_up.map((event) => (
                <li key={event.id} className="flex flex-wrap items-baseline justify-between gap-2 py-3 text-sm">
                  <Link href={`/staff/event/?id=${event.id}`} className="font-semibold text-navy-900 hover:underline">
                    {event.title}
                  </Link>
                  <span className="text-muted">
                    {EVENT_KINDS[event.kind as EventKind] ?? event.kind} · {event.department} · {formatDateTime(event.starts_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        <span>Counted {formatDateTime(data.generated_at)}. Reload the page for the latest.</span>
        <Link href="/staff/insights/" className="inline-flex items-center gap-1 font-semibold text-navy-900 hover:underline">
          <Lightbulb aria-hidden="true" className="size-3.5" /> Insights has the KPI comparison and per-department views
        </Link>
      </p>
    </div>
  );
}

/** Marking progress per phase: teams with a submitted sheet, with marks started, and not started; never the marks. */
function Assessment({ phases }: { phases: OverviewPhase[] }) {
  return (
    <ChartPanel
      title="Assessment"
      id="assessment"
      description="Each phase that has opened, and how far marking has got. A team counts as submitted once one of its assessors has submitted their sheet."
      table={{
        head: ["Phase", "Department", "State", "Teams", "Sheet submitted", "Marks started", "Not started", "Marks entered", "Judges", "Panels", "Present", "Absent"],
        rows: phases.map((p) => [
          `${p.phase} (${p.run})`,
          p.department,
          PHASE_STATE[p.state].label,
          p.teams,
          p.sheet_submitted,
          Math.max(p.marks_started - p.sheet_submitted, 0),
          Math.max(p.teams - Math.max(p.marks_started, p.sheet_submitted), 0),
          p.marks,
          p.judges,
          p.panels,
          p.present,
          p.absent,
        ]),
      }}
    >
      {phases.length === 0 ? (
        <Empty>No phase has opened for marking yet.</Empty>
      ) : (
        <div className="space-y-6">
          <StackedBars
            rows={phases.map((p) => ({
              label: `${p.department} · ${p.phase}`,
              values: {
                submitted: p.sheet_submitted,
                started: Math.max(p.marks_started - p.sheet_submitted, 0),
                waiting: Math.max(p.teams - Math.max(p.marks_started, p.sheet_submitted), 0),
              },
            }))}
            series={MARKING_SERIES}
          />
          <ul className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {phases.map((p) => (
              <li key={p.id} className="rounded-2xl bg-surface p-4 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-navy-900">
                    {p.department} · {p.phase}
                  </span>
                  <Pill tone={PHASE_STATE[p.state].tone}>{PHASE_STATE[p.state].label}</Pill>
                </div>
                <p className="mt-1 text-muted">
                  {p.run} · {p.batch}
                </p>
                <dl className="mt-3 grid grid-cols-3 gap-2">
                  <Figure label="Teams marked" value={`${fmt(Math.max(p.marks_started, p.sheet_submitted))}/${fmt(p.teams)}`} />
                  <Figure label="Judges" value={fmt(p.judges)} />
                  <Figure label="Panels" value={fmt(p.panels)} />
                  <Figure label="Marks entered" value={fmt(p.marks)} />
                  <Figure label="Present" value={fmt(p.present)} />
                  <Figure label="Absent" value={fmt(p.absent)} />
                </dl>
              </li>
            ))}
          </ul>
          <More href="/staff/assessment/">Open Assessment for panels, progress and results</More>
        </div>
      )}
    </ChartPanel>
  );
}

function Tile({ Icon, label, value, detail, href }: { Icon: LucideIcon; label: string; value: string; detail: string; href: string }) {
  return (
    <li>
      <Link href={href} className="group flex h-full flex-col rounded-3xl bg-white p-5 ring-1 ring-line transition hover:ring-navy-900/30">
        <span className="flex items-center justify-between gap-2">
          <span className="text-sm font-semibold text-muted">{label}</span>
          <span className="flex size-9 items-center justify-center rounded-xl bg-navy-900/5 text-navy-900">
            <Icon aria-hidden="true" className="size-[18px]" />
          </span>
        </span>
        <span className="mt-2 font-display text-3xl font-bold text-navy-900">{value}</span>
        <span className="mt-1 text-xs text-muted">{detail}</span>
      </Link>
    </li>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[11px] font-semibold uppercase tracking-wider text-muted">{label}</dt>
      <dd className="tabular font-semibold text-ink">{value}</dd>
    </div>
  );
}

function More({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:underline">
      {children} <ArrowRight aria-hidden="true" className="size-4" />
    </Link>
  );
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="text-sm text-muted">{children}</p>;
}
