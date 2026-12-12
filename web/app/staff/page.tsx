"use client";

import Link from "next/link";
import { ArrowRight, BellRing, ChartPie, Send, UserX, ClipboardList, FileSpreadsheet, History, Lightbulb, Settings, Shuffle, Users, UsersRound, type LucideIcon } from "lucide-react";
import { AppShell, useActiveRole } from "@/components/AppShell";
import { Overview } from "@/components/insights/Overview";
import { SignedIn } from "@/components/SignedIn";
import { Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, SectionTitle } from "@/components/ui/Page";
import type { RoleName } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { api } from "@/lib/api/client";
import { roleLabel } from "@/lib/roles";
import { useQuery } from "@/lib/use-query";

/** Staff home per role (Phase 1 step 8): what is waiting, the dashboard for admins (University or department), then the tools. */
export default function StaffHomePage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <StaffHome />
      </AppShell>
    </SignedIn>
  );
}

// What each role will find here, so the first sign-in explains itself.
const COMING: Record<RoleName, string> = {
  super_admin: "Settings, people and roles, imports and the activity log for every department.",
  dean: "Your department's projects, topic approvals and project-change decisions.",
  dept_admin: "Imports, people and roles, the Project Bank and allocation for your department.",
  project_coordinator: "The Project Bank, teams, allocation and change requests for your department.",
  class_coordinator: "Who in your section is behind on proposals, reviews and submissions.",
  mentor: "Your teams' progress sheets, notes, proposals and the marks you give.",
  committee_member: "The Mini Project teams mapped to your committee.",
  judge: "Today's room and the teams you score.",
  external_examiner: "The teams you are assigned to assess.",
};

const TOOLS: { href: string; title: string; text: string; Icon: LucideIcon; roles: RoleName[] }[] = [
  {
    href: "/staff/bank/",
    title: "Project Bank",
    text: "Propose project ideas, review them, and see what the department offers.",
    Icon: Lightbulb,
    roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator", "mentor", "committee_member", "judge"],
  },
  {
    href: "/staff/people/",
    title: "People",
    text: "Find students and staff, see their details and give roles.",
    Icon: Users,
    roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator"],
  },
  {
    href: "/staff/teams/",
    title: "Teams",
    text: "Form teams, add members and mentors, and see every team you look after.",
    Icon: UsersRound,
    roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator", "mentor", "committee_member"],
  },
  {
    href: "/staff/allocation/",
    title: "Allocation",
    text: "Give each team an approved idea from the Project Bank.",
    Icon: Shuffle,
    roles: ["super_admin", "dept_admin", "project_coordinator"],
  },
  {
    href: "/staff/imports/",
    title: "Imports",
    text: "Bring in students, staff, sections, roles and Project Bank lists from Excel.",
    Icon: FileSpreadsheet,
    roles: ["super_admin", "dean", "dept_admin", "project_coordinator"],
  },
  {
    href: "/staff/insights/",
    title: "Insights",
    text: "Teams, ideas, proposals, mentors, events and activity as charts.",
    Icon: ChartPie,
    roles: ["super_admin", "dean", "dept_admin", "project_coordinator"],
  },
  { href: "/staff/log/", title: "Activity log", text: "Every change, who made it, when and why.", Icon: History, roles: ["super_admin", "dean", "dept_admin", "project_coordinator"] },
  { href: "/staff/settings/", title: "Settings", text: "Departments, terms, switches and the release freeze.", Icon: Settings, roles: ["super_admin"] },
];

function StaffHome() {
  const { person } = useMe();
  const active = useActiveRole();
  const tools = TOOLS.filter((tool) => active && tool.roles.includes(active.role));
  const waiting = useQuery("waiting", api.waiting);
  // The dashboard: the University for a super admin; their department for a Dean, department admin or project coordinator.
  const dashboard =
    active?.role === "super_admin"
      ? { scope: "University", department: undefined }
      : active && ["dean", "dept_admin", "project_coordinator"].includes(active.role) && active.scope_type === "department" && active.scope_id
        ? { scope: active.scope_label, department: Number(active.scope_id) }
        : null;
  return (
    <>
      <PageHeader eyebrow={active ? roleLabel(active) : "Staff"} title={`Hi ${firstName(person.name)}`} description={person.department ?? undefined} />
      {person.roles.length === 0 ? (
        <Notice title="You don't have a role yet">
          Your department admin gives staff their roles (mentor, judge, coordinator). Once they have, reload this page to see your work here.
        </Notice>
      ) : (
        <div className="space-y-8">
          <Panel title="Waiting for you" id="waiting">
            {waiting.data && waiting.data.length > 0 ? (
              <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {waiting.data.map((item) => (
                  <li key={item.key}>
                    <Link href={item.link} className="flex items-center gap-4 rounded-2xl bg-surface p-4 ring-1 ring-line transition hover:ring-navy-900/30">
                      <span className="font-display text-3xl font-bold text-brand-600">{item.count}</span>
                      <span className="text-sm font-semibold text-navy-900">{item.title}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="flex items-start gap-4">
                <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
                  <ClipboardList aria-hidden="true" className="size-5" />
                </span>
                <div>
                  <p className="font-semibold text-ink">{waiting.loading ? "Checking…" : "Nothing waiting for you"}</p>
                  {active && <p className="mt-1 text-sm text-muted">What you look after: {COMING[active.role].charAt(0).toLowerCase() + COMING[active.role].slice(1)}</p>}
                </div>
              </div>
            )}
          </Panel>
          {person.roles.some((role) => REMINDER_ROLES.includes(role.role)) && (
            <EmailShortcuts absent={person.roles.some((role) => ABSENCE_ROLES.includes(role.role))} />
          )}
          {dashboard && (
            <section aria-labelledby="dashboard">
              <SectionTitle title={`${dashboard.scope} at a glance`} id="dashboard" meta="Click a number to open its page" />
              <Overview department={dashboard.department} />
            </section>
          )}
          {tools.length > 0 && (
            <section aria-labelledby={dashboard ? "tools" : undefined}>
              {dashboard && <SectionTitle title="Shortcuts" id="tools" />}
              <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {tools.map(({ href, title, text, Icon }) => (
                  <li key={href}>
                    <Link href={href} className="group flex h-full flex-col rounded-3xl bg-white p-6 ring-1 ring-line transition hover:-translate-y-0.5 hover:shadow-lg hover:shadow-navy-900/5 hover:ring-navy-900/20">
                      <span className="flex size-11 items-center justify-center rounded-2xl bg-navy-900 text-white">
                        <Icon aria-hidden="true" className="size-5" />
                      </span>
                      <span className="mt-5 font-display text-lg font-bold text-navy-900">{title}</span>
                      <span className="mt-1 flex-1 text-sm text-muted">{text}</span>
                      <span className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-brand-600">
                        Open <ArrowRight aria-hidden="true" className="size-4 transition group-hover:translate-x-0.5" />
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
    </>
  );
}

// marking.remind and attendance.notify (docs/plan/roles-and-permissions.md).
const REMINDER_ROLES: RoleName[] = ["super_admin", "dean", "dept_admin", "project_coordinator"];
const ABSENCE_ROLES: RoleName[] = ["super_admin", "dept_admin", "project_coordinator"];

/** The emails after a review, in plain sight on the home page (12 Dec 2026). */
function EmailShortcuts({ absent }: { absent: boolean }) {
  const links: { href: string; label: string; Icon: LucideIcon; primary?: boolean }[] = [
    { href: "/staff/messages/?tab=marking", label: "Remind faculty with marks to give", Icon: BellRing, primary: true },
    ...(absent ? [{ href: "/staff/messages/?tab=absent", label: "Email absent students", Icon: UserX }] : []),
    { href: "/staff/messages/", label: "Message students", Icon: Send },
  ];
  return (
    <section aria-labelledby="emails" className="rounded-3xl bg-brand-50 p-5 ring-1 ring-brand-100">
      <h2 id="emails" className="font-display text-lg font-bold text-navy-900">
        Emails and reminders
      </h2>
      <p className="mt-1 text-sm text-muted">Remind judges and guides who have not given their marks (the dean gets the list), email absent students, or message students.</p>
      <div className="mt-4 flex flex-wrap gap-3">
        {links.map(({ href, label, Icon, primary }) => (
          <Link
            key={href}
            href={href}
            className={`inline-flex min-h-11 items-center gap-2 rounded-full px-5 text-sm font-semibold transition ${primary ? "bg-brand-600 text-white hover:bg-brand-700" : "bg-white text-navy-900 ring-1 ring-line hover:ring-navy-900/30"}`}
          >
            <Icon aria-hidden="true" className="size-4" /> {label}
          </Link>
        ))}
      </div>
    </section>
  );
}

/** "Mr. Ankit Kumar" → "Ankit": the first word that is not a title. */
function firstName(name: string): string {
  const words = name.split(/\s+/).filter(Boolean);
  return words.find((word) => !/^(dr|mr|mrs|ms|miss|prof|er|sh|smt)\.?$/i.test(word)) ?? words[0] ?? name;
}
