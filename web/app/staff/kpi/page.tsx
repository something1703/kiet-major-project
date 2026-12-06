"use client";

import Link from "next/link";
import { useState } from "react";
import { CheckCircle2, CircleDashed, TriangleAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Field, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { KpiTile } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { useQuery } from "@/lib/use-query";

const COUNT_WORDS: Record<string, string> = {
  students: "Students in teams",
  industry_sponsored: "Industry-sponsored projects",
  industry_mentors: "Industry mentors",
  publications: "Publications",
  ipr: "Patents",
  products: "Products",
  startups: "Start-ups",
};

const pct = (value: number | null) => (value === null ? "—" : `${Math.round(value * 100)}%`);

/** KPIs (Phase 5 step 1; Major Policy §12): each with its target and status in words, a trend, and the teams behind it. */
export default function KpiPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Kpis />
      </AppShell>
    </SignedIn>
  );
}

function Kpis() {
  const me = useMe();
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
  const own = me.person.roles.find((role) => role.scope_type === "department" && ["dean", "dept_admin", "project_coordinator"].includes(role.role));
  const [department, setDepartment] = useState<string>(superAdmin ? "" : (own?.scope_id ?? ""));
  const departments = useQuery(superAdmin ? "departments" : null, api.departments);
  const board = useQuery(`kpis-${department}`, () => api.kpis(department ? Number(department) : undefined));
  const [open, setOpen] = useState<string | null>(null);
  return (
    <>
      <PageHeader eyebrow="Reports" title="KPIs" description="The policy's targets, measured from the portal's own records. Open a tile to see the teams behind it." />
      {superAdmin && (
        <Field id="kpi-department" label="Department" className="mb-6 max-w-sm">
          <Select id="kpi-department" value={department} onChange={(event) => setDepartment(event.target.value)}>
            <option value="">University</option>
            {departments.data?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.code} · {d.name}
              </option>
            ))}
          </Select>
        </Field>
      )}
      {board.error && <Notice tone="error">{board.error}</Notice>}
      {board.loading && !board.data && <Loading />}
      {board.data && (
        <div className="space-y-8">
          <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {board.data.tiles.map((tile) => (
              <li key={tile.key}>
                <Tile tile={tile} open={open === tile.key} onToggle={() => setOpen(open === tile.key ? null : tile.key)} department={department} />
              </li>
            ))}
          </ul>
          <Panel title="Also counted" id="counts">
            <dl className="grid gap-4 sm:grid-cols-3 lg:grid-cols-4">
              {Object.entries(board.data.counts).map(([key, value]) => (
                <div key={key}>
                  <dt className="text-xs font-semibold uppercase tracking-wider text-muted">{COUNT_WORDS[key] ?? key}</dt>
                  <dd className="font-display text-2xl font-bold text-navy-900">{value.toLocaleString("en-IN")}</dd>
                </div>
              ))}
            </dl>
          </Panel>
        </div>
      )}
    </>
  );
}

function Tile({ tile, open, onToggle, department }: { tile: KpiTile; open: boolean; onToggle: () => void; department: string }) {
  const teams = useQuery(open ? `kpi-teams-${tile.key}-${department}` : null, () => api.kpiTeams(tile.key, department ? Number(department) : undefined));
  const status =
    tile.status === "met"
      ? { word: "On target", Icon: CheckCircle2, tone: "text-emerald-700" }
      : tile.status === "below"
        ? { word: tile.direction === "at_most" ? "Above target" : "Below target", Icon: TriangleAlert, tone: "text-amber-800" }
        : { word: "No teams yet", Icon: CircleDashed, tone: "text-muted" };
  const target = tile.direction === "at_most" ? `target ${tile.target === 0 ? "none" : pct(tile.target)}` : `target ${pct(tile.target)}`;
  return (
    <div className="h-full rounded-3xl bg-white p-5 ring-1 ring-line">
      <button type="button" onClick={onToggle} aria-expanded={open} className="w-full text-left">
        <p className="text-sm font-semibold text-navy-900">{tile.label}</p>
        <p className="mt-2 font-display text-3xl font-bold text-navy-900">{tile.key === "repeated" ? tile.numerator : pct(tile.value)}</p>
        <p className="mt-1 text-xs text-muted">
          {tile.numerator} of {tile.denominator} teams · {target}
        </p>
        <p className={`mt-2 inline-flex items-center gap-1 text-sm font-semibold ${status.tone}`}>
          <status.Icon aria-hidden="true" className="size-4" /> {status.word}
        </p>
        <Sparkline points={tile.trend.map((p) => p.value)} />
      </button>
      {open && (
        <div className="mt-3 border-t border-line pt-3 text-sm">
          {teams.loading && <Loading />}
          {teams.data && teams.data.length === 0 && <p className="text-muted">No teams to show.</p>}
          <ul className="max-h-56 space-y-1 overflow-y-auto">
            {teams.data?.map((team) => (
              <li key={team.team_id}>
                <Link href={`/staff/team/?id=${team.team_id}`} className="font-semibold text-navy-900 hover:underline">
                  {team.code}
                </Link>{" "}
                <span className="text-muted">{team.title || "no project yet"}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/** A small trend line of the last 30 snapshots (a summary; the numbers are in the tile). */
function Sparkline({ points }: { points: (number | null)[] }) {
  const values = points.filter((p): p is number => p !== null);
  if (values.length < 2) return null;
  const width = 160;
  const height = 32;
  const path = values.map((v, i) => `${i === 0 ? "M" : "L"}${(i / (values.length - 1)) * width},${height - v * height}`).join(" ");
  return (
    <svg aria-hidden="true" viewBox={`0 0 ${width} ${height}`} className="mt-3 h-8 w-40">
      <path d={path} fill="none" stroke="currentColor" strokeWidth="2" className="text-brand-600" />
    </svg>
  );
}
