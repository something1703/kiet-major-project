"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { GridTeam } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { count } from "@/lib/format";
import { TEAM_STATUS } from "@/lib/teams";
import { useQuery } from "@/lib/use-query";

/** Class coordinator "My section" (Phase 2 step 6): every student with their Mini and Major team, mentor and status. */
export default function SectionPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <Section />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function Section() {
  const me = useMe();
  const sections = me.person.roles.filter((role) => role.role === "class_coordinator" && role.scope_id);
  const id = useSearchParams().get("id") ?? (sections.length === 1 ? sections[0].scope_id : null);
  const grid = useQuery(id ? `grid-${id}` : null, () => api.sectionGrid(id ?? ""));
  if (!id)
    return (
      <>
        <PageHeader eyebrow="Class coordinator" title="My sections" />
        {sections.length === 0 ? (
          <EmptyState title="You don't coordinate a section">Your department admin gives class coordinators their sections.</EmptyState>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2">
            {sections.map((role) => (
              <li key={role.id}>
                <Link href={`/staff/section/?id=${role.scope_id}`} className="block rounded-2xl bg-white p-5 font-semibold text-navy-900 ring-1 ring-line hover:ring-navy-900/30">
                  {role.scope_label}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </>
    );
  if (grid.error) return <Notice tone="error">{grid.error}</Notice>;
  if (!grid.data) return <Loading />;
  const students = grid.data.students;
  const without = (programme: "mini" | "major") => students.filter((student) => student.active && !student[programme]).length;
  return (
    <>
      <PageHeader
        eyebrow="Class coordinator"
        title={grid.data.section}
        description={`${count(students.length, "student")} · ${without("major")} without a Major team · ${without("mini")} without a Mini team`}
      />
      {students.length === 0 ? (
        <EmptyState title="No students in this section yet">The department imports them from Excel.</EmptyState>
      ) : (
        <TableFrame label={`Students of ${grid.data.section}`} minWidth="min-w-[860px]">
          <thead>
            <tr>
              <th scope="col" className={thClass}>Student</th>
              <th scope="col" className={thClass}>Major Project</th>
              <th scope="col" className={thClass}>Mini Project</th>
            </tr>
          </thead>
          <tbody>
            {students.map((student) => (
              <tr key={student.id}>
                <td className={tdClass}>
                  <span className="font-semibold text-ink">{student.name}</span>
                  <span className="block text-xs text-muted">
                    {student.roll_no}
                    {!student.active && " · inactive"}
                  </span>
                </td>
                <td className={tdClass}>
                  <Cell team={student.major} />
                </td>
                <td className={tdClass}>
                  <Cell team={student.mini} />
                </td>
              </tr>
            ))}
          </tbody>
        </TableFrame>
      )}
    </>
  );
}

function Cell({ team }: { team: GridTeam | null }) {
  if (!team) return <Pill tone="orange">No team</Pill>;
  return (
    <div className="text-sm">
      <Link href={`/staff/team/?id=${team.id}`} className="font-semibold text-navy-900 hover:text-brand-600 hover:underline">
        {team.code}
      </Link>{" "}
      <Pill tone={TEAM_STATUS[team.status].tone}>{TEAM_STATUS[team.status].label}</Pill>
      <span className="block text-ink">{team.title || <span className="text-muted">No project yet</span>}</span>
      <span className="block text-xs text-muted">{team.mentor ?? "No mentor yet"}</span>
      <span className="mt-1 flex flex-wrap gap-1">
        <Pill tone={team.proposal === "approved" ? "green" : team.proposal ? "sky" : "orange"}>{team.proposal ? `Proposal: ${team.proposal.replace("_", " ")}` : "No proposal"}</Pill>
        <Pill tone={team.last_review ? "slate" : "orange"}>{team.last_review ? `Reviewed ${team.last_review}` : "No review yet"}</Pill>
        {team.rejections > 0 && <Pill tone="red">{`${team.rejections} rejected`}</Pill>}
      </span>
    </div>
  );
}
