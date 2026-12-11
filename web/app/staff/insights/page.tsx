"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { AppShell } from "@/components/AppShell";
import { BarList, ChartPanel, Columns, HeatTable, StackedBars, StatTile, fmt, pct } from "@/components/charts/Charts";
import { SignedIn } from "@/components/SignedIn";
import { Field, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { Insights } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { STATUS as BANK_STATUS } from "@/lib/bank";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const TEAM_SERIES = [
  { key: "forming", label: "Forming" },
  { key: "active", label: "Active" },
  { key: "completed", label: "Completed" },
  { key: "withdrawn", label: "Withdrawn" },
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
const monthName = (month: string) => new Date(`${month}-01T00:00:00`).toLocaleDateString("en-IN", { month: "short", year: "2-digit" });
const dayName = (day: string) => new Date(`${day}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

/** Insights (docs/plan/05 §"Insights"): the department's (or the University's) projects at a glance, as charts. */
export default function InsightsPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <InsightsView />
      </AppShell>
    </SignedIn>
  );
}

function InsightsView() {
  const me = useMe();
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
  const own = me.person.roles.find((role) => role.scope_type === "department" && ["dean", "dept_admin", "project_coordinator"].includes(role.role));
  const [department, setDepartment] = useState<string>(superAdmin ? "" : (own?.scope_id ?? ""));
  const departments = useQuery(superAdmin ? "departments" : null, api.departments);
  const board = useQuery(`insights-${department}`, () => api.insights(department ? Number(department) : undefined));
  return (
    <>
      <PageHeader
        eyebrow="Reports"
        title="Insights"
        description="Teams, ideas, proposals, mentors, events and activity as charts, counted from the portal's records as they are now. Hover or tab to a bar for its numbers; Show table gives them all."
      />
      {superAdmin && (
        <Field id="insights-department" label="Department" className="mb-6 max-w-sm">
          <Select id="insights-department" value={department} onChange={(event) => setDepartment(event.target.value)}>
            <option value="">University (every department)</option>
            {departments.data?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.code} · {d.name}
              </option>
            ))}
          </Select>
        </Field>
      )}
      {board.error && <Notice tone="error">{board.error}</Notice>}
      {!board.data && !board.error && <Loading />}
      {board.data && <Board data={board.data} university={!department} />}
    </>
  );
}

function Board({ data, university }: { data: Insights; university: boolean }) {
  const head = data.headline;
  const teamRows = data.teams_by_status.map((row) => ({ label: row.label, values: { forming: row.forming, active: row.active, completed: row.completed, withdrawn: row.withdrawn } }));
  const thisMonth = new Date().toISOString().slice(0, 7);
  return (
    <div className="space-y-6">
      <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <li>
          <StatTile label="Students in a team" value={pct(head.in_team, head.students)} detail={`${fmt(head.in_team)} of ${fmt(head.students)} active students`} />
        </li>
        <li>
          <StatTile label="Teams working" value={fmt(head.live_teams)} detail="Forming or active" />
        </li>
        <li>
          <StatTile
            label="Teams without a supervisor"
            value={fmt(head.without_supervisor)}
            detail={
              head.without_supervisor
                ? `${head.without_supervisor_codes?.length ? `${head.without_supervisor_codes.join(", ")}. ` : ""}Allocate an idea and supervisor to each`
                : `All supervised · ${fmt(head.mentors)} mentors`
            }
          />
        </li>
        <li>
          <StatTile label="Events in the next 30 days" value={fmt(head.upcoming_events)} detail="Published" />
        </li>
      </ul>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ChartPanel
          title={university ? "Teams by department" : "Teams by programme"}
          id="teams-by-status"
          description="Every team, by where it stands."
          table={{ head: [university ? "Department" : "Programme", ...TEAM_SERIES.map((s) => s.label), "In all"], rows: data.teams_by_status.map((r) => [r.label, r.forming, r.active, r.completed, r.withdrawn, r.forming + r.active + r.completed + r.withdrawn]) }}
        >
          {teamRows.length ? <StackedBars rows={teamRows} series={TEAM_SERIES} /> : <Empty>No teams yet.</Empty>}
        </ChartPanel>

        <ChartPanel
          title="Students placed in a team"
          id="placement"
          description={university ? "Share of each department's active students in a forming or active team." : "Share of each batch's active students in a forming or active team."}
          table={{ head: [university ? "Department" : "Batch", "Students", "In a team", "Share"], rows: data.placement.map((r) => [r.label, r.students, r.in_team, pct(r.in_team, r.students)]) }}
        >
          {data.placement.length ? (
            <BarList
              rows={data.placement.map((r) => ({ label: r.label, value: r.students ? r.in_team / r.students : 0, tip: [{ label: "in a team", value: `${fmt(r.in_team)} of ${fmt(r.students)}` }] }))}
              max={1}
              format={(v) => `${Math.round(v * 100)}%`}
              tipLabel="placed"
            />
          ) : (
            <Empty>No students yet.</Empty>
          )}
        </ChartPanel>

        <ChartPanel
          title="Project Bank"
          id="bank"
          description="Ideas by review status (drafts not counted)."
          table={{ head: ["Status", "Ideas"], rows: data.bank.map((r) => [BANK_STATUS[r.status as keyof typeof BANK_STATUS]?.label ?? r.status, r.count]) }}
        >
          <BarList rows={data.bank.map((r) => ({ label: BANK_STATUS[r.status as keyof typeof BANK_STATUS]?.label ?? r.status, value: r.count }))} tipLabel="ideas" />
        </ChartPanel>

        <ChartPanel
          title="Proposals"
          id="proposals"
          description="Each working team's latest proposal."
          table={{ head: ["Status", "Teams"], rows: data.proposals.map((r) => [PROPOSAL_WORDS[r.status] ?? r.status, r.count]) }}
        >
          <BarList rows={data.proposals.map((r) => ({ label: PROPOSAL_WORDS[r.status] ?? r.status, value: r.count }))} tipLabel="teams" />
        </ChartPanel>

        <ChartPanel
          title="Mentor load"
          id="mentor-load"
          description={`How many working teams each of ${fmt(head.mentors)} current mentors has (supervisor or co-supervisor).`}
          table={{ head: ["Teams per mentor", "Mentors"], rows: data.mentor_load.map((r) => [r.teams, r.mentors]) }}
        >
          <Columns points={data.mentor_load.map((r) => ({ label: r.teams, value: r.mentors, title: `${r.teams} team${r.teams === "1" ? "" : "s"} each`, tip: [] }))} height={150} />
          <p className="mt-2 text-xs text-muted">Teams per mentor, along the bottom; mentors, up the side.</p>
        </ChartPanel>

        <ChartPanel
          title="Events by month"
          id="events"
          description="Published events, five months back to two ahead. Hover a month for its attendance."
          table={{
            head: ["Month", "Events", "Present", "Absent", "On leave", "Attendance"],
            rows: data.events.map((r) => [monthName(r.month), r.events, r.present, r.absent, r.leave ?? 0, pct(r.present, r.present + r.absent + (r.leave ?? 0))]),
          }}
        >
          <Columns
            highlight={monthName(thisMonth)}
            points={data.events.map((r) => ({
              label: monthName(r.month),
              value: r.events,
              tip: (() => {
                const marked = r.present + r.absent + (r.leave ?? 0);
                return marked ? [{ label: "attendance", value: `${pct(r.present, marked)} (${fmt(r.present)} of ${fmt(marked)})` }] : [];
              })(),
            }))}
            height={150}
          />
          <p className="mt-2 text-xs text-muted">
            This month is solid. <Link href="/staff/events/" className="font-semibold text-navy-900 underline-offset-4 hover:underline">Events</Link> lists them with their attendance.
          </p>
        </ChartPanel>
      </div>

      {data.activity && (
        <ChartPanel
          title="Activity, last 30 days"
          id="activity"
          description="Changes recorded in the activity log each day (India time)."
          table={{ head: ["Day", "Changes"], rows: data.activity.map((r) => [dayName(r.date), r.count]) }}
        >
          <Columns points={data.activity.map((r) => ({ label: dayName(r.date), value: r.count, tip: [] }))} labelEvery={5} />
          <p className="mt-2 text-xs text-muted">
            Who changed what, and why, is in the{" "}
            <Link href="/staff/log/" className="font-semibold text-navy-900 underline-offset-4 hover:underline">
              activity log
            </Link>
            .
          </p>
        </ChartPanel>
      )}

      {data.kpis && <KpiMatrix data={data} />}

      <p className="text-xs text-muted">Counted {formatDateTime(data.generated_at)}. Reload the page for the latest.</p>
    </div>
  );
}

/** The University view: every KPI for every department, shaded by how much of it is met. */
function KpiMatrix({ data }: { data: Insights }) {
  const keys = Object.keys(data.kpi_labels);
  const rows = (data.kpis ?? []).map((row) => ({
    label: row.department,
    title: row.name,
    cells: keys.map((key) => {
      const { numerator: n, denominator: d } = row.kpis[key];
      const repeated = data.kpi_targets[key].direction === "at_most";
      return {
        // For "repeated" fewer is better, so it is shaded by the share that are not repeats.
        share: d ? (repeated ? 1 - n / d : n / d) : null,
        text: d ? (repeated ? fmt(n) : pct(n, d)) : "—",
        tip: `${data.kpi_labels[key]}: ${n} of ${d} teams`,
      };
    }),
  }));
  return (
    <Panel
      title="KPIs by department"
      id="kpi-matrix"
      description="The share of each department's teams meeting each KPI; darker is better. Repeated projects shows the count (target none). Open KPIs for the teams behind a number."
    >
      <div className="mt-5">
        {rows.length ? <HeatTable rows={rows} columns={keys.map((key) => data.kpi_labels[key])} label="KPIs by department" /> : <Empty>No departments yet.</Empty>}
        <p className="mt-2 text-xs text-muted">
          A dash means no teams the KPI applies to.{" "}
          <Link href="/staff/kpi/" className="font-semibold text-navy-900 underline-offset-4 hover:underline">
            KPIs
          </Link>{" "}
          has the targets and trends.
        </p>
      </div>
    </Panel>
  );
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="text-sm text-muted">{children}</p>;
}
