"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useState, type ReactNode } from "react";
import { CalendarClock, CalendarDays, CircleHelp, MessageSquareHeart, ChartColumn, ChartPie, ClipboardCheck, Gauge, CalendarRange, FileSpreadsheet, GitPullRequestArrow, Grid3x3, History, House, Landmark, Lightbulb, LogOut, Mail, Menu, Settings, Shuffle, UserPlus, UserRound, Users, UsersRound, X, type LucideIcon } from "lucide-react";
import type { Me, Role, RoleName } from "@/lib/api/types";
import { useAuth, useMe } from "@/lib/auth/AuthProvider";
import { rememberRole, rememberedRole, roleLabel } from "@/lib/roles";
import { Bell } from "./Bell";
import { KietLogo, Wordmark } from "./Brand";
import { GuideAbsenceAlert } from "./AbsenceAlerts";
import { MarkingBanner } from "./MarkingBanner";

const ActiveRoleContext = createContext<Role | null>(null);

/** The role the staff area is acting as (null for students, or staff without a role yet). */
export function useActiveRole(): Role | null {
  return useContext(ActiveRoleContext);
}

/** The frame around every signed-in page: the student portal or the staff panel (ui-ux §3 AppShell). */
export function AppShell({ children }: { children: ReactNode }) {
  const me = useMe();
  return me.person.kind === "student" ? <StudentShell me={me}>{children}</StudentShell> : <StaffShell me={me}>{children}</StaffShell>;
}

function isActive(pathname: string, href: string, also: string[] = []) {
  // The static export uses trailing slashes ("/staff/people/"), so compare without them.
  const path = pathname.replace(/\/+$/, "") || "/";
  const target = href.replace(/\/+$/, "") || "/";
  if (also.some((prefix) => path.startsWith(prefix))) return true;
  return target === "/" || target === "/staff" ? path === target : path === target || path.startsWith(`${target}/`);
}

// ---------- Students: InnoTech26's portal frame ----------

const STUDENT_TABS = [
  { label: "Home", href: "/" },
  { label: "My team", href: "/team/" },
  { label: "Schedule", href: "/schedule/" },
  { label: "Results", href: "/results/" },
  { label: "Profile", href: "/profile/" },
  { label: "Feedback", href: "/feedback/" },
];

function StudentShell({ me, children }: { me: Me; children: ReactNode }) {
  const pathname = usePathname();
  const { signOut } = useAuth();
  return (
    <div className="flex min-h-screen flex-col bg-surface">
      <header className="sticky top-0 z-40 border-b border-line bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <Link href="/" className="flex shrink-0 items-center gap-3" aria-label="KIET Projects home">
            <KietLogo className="h-8 w-auto sm:h-9" priority />
            <span aria-hidden="true" className="h-8 w-px bg-line" />
            <Wordmark className="hidden min-[400px]:inline" />
          </Link>
          <div className="flex items-center gap-3">
            <Bell href="/notifications/" />
            <Link href="/help/" aria-label="Help" className="inline-flex size-11 items-center justify-center rounded-full text-navy-900 transition hover:bg-surface">
              <CircleHelp aria-hidden="true" className="size-5" />
            </Link>
            <span className="hidden max-w-56 truncate text-sm text-muted md:block">{me.person.email}</span>
            <button type="button" onClick={signOut} className="inline-flex min-h-11 items-center gap-2 rounded-full px-3 text-sm font-semibold text-navy-900 transition hover:bg-surface">
              <LogOut aria-hidden="true" className="size-4" />
              Sign out
            </button>
          </div>
        </div>
        <nav aria-label="Portal" className="mx-auto max-w-6xl overflow-x-auto px-4 sm:px-6 lg:px-8">
          <ul className="-mb-px flex gap-1">
            {STUDENT_TABS.map((tab) => {
              const active = isActive(pathname, tab.href);
              return (
                <li key={tab.href}>
                  <Link
                    href={tab.href}
                    aria-current={active ? "page" : undefined}
                    className={`inline-flex min-h-11 items-end whitespace-nowrap border-b-2 px-3 pb-3 text-sm font-semibold transition-colors ${active ? "border-brand-500 text-ink" : "border-transparent text-muted hover:text-ink"}`}
                  >
                    {tab.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 animate-fade-up px-4 py-10 sm:px-6 sm:py-12 lg:px-8">{children}</main>
      <footer className="border-t border-line bg-white">
        <div className="mx-auto flex max-w-6xl flex-col gap-1 px-4 py-6 text-sm text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <p>KIET Projects · KIET Deemed to be University</p>
          <p>Something wrong? Contact your class coordinator or project coordinator.</p>
        </div>
      </footer>
    </div>
  );
}

// ---------- Staff: InnoTech26's panel frame ----------

// highlight: where presentations and marking are run, so it stands out in the menu.
type NavItem = { href: string; label: string; Icon: LucideIcon; roles: RoleName[] | "all"; also?: string[]; highlight?: boolean };

const NAV: { title: string; items: NavItem[] }[] = [
  { title: "Dashboard", items: [{ href: "/staff/", label: "Home", Icon: House, roles: "all" }] },
  {
    title: "Projects",
    items: [
      { href: "/staff/bank/", label: "Project Bank", Icon: Lightbulb, roles: "all" },
      {
        href: "/staff/teams/",
        label: "Teams",
        Icon: UsersRound,
        roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator", "mentor", "committee_member"],
        also: ["/staff/team"],
      },
      { href: "/staff/allocation/", label: "Allocation", Icon: Shuffle, roles: ["super_admin", "dept_admin", "project_coordinator"] },
      { href: "/staff/events/", label: "Events", Icon: CalendarDays, roles: "all", also: ["/staff/event"] },
      {
        href: "/staff/change-requests/",
        label: "Change requests",
        Icon: GitPullRequestArrow,
        roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "mentor", "committee_member"],
      },
      { href: "/staff/section/", label: "My section", Icon: Grid3x3, roles: ["class_coordinator"] },
      { href: "/staff/judge/", label: "Judging", Icon: ClipboardCheck, roles: ["judge", "external_examiner", "mentor"], highlight: true },
      { href: "/staff/assessment/", label: "Assessment", Icon: Gauge, roles: ["super_admin", "dean", "dept_admin", "project_coordinator"], highlight: true },
      {
        href: "/staff/committees/",
        label: "Committees",
        Icon: Landmark,
        roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "committee_member"],
        also: ["/staff/committee"],
      },
    ],
  },
  {
    title: "People",
    items: [
      {
        href: "/staff/people/",
        label: "People",
        Icon: Users,
        roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator", "mentor", "committee_member"],
        also: ["/staff/person"],
      },
      {
        href: "/staff/registration/",
        label: "Registration",
        Icon: UserPlus,
        roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator"],
      },
      {
        href: "/staff/messages/",
        label: "Send emails",
        Icon: Mail,
        roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator", "mentor"],
      },
      { href: "/staff/imports/", label: "Imports", Icon: FileSpreadsheet, roles: ["super_admin", "dean", "dept_admin", "project_coordinator"] },
    ],
  },
  {
    title: "Records",
    items: [
      { href: "/staff/insights/", label: "Insights", Icon: ChartPie, roles: ["super_admin", "dean", "dept_admin", "project_coordinator"] },
      { href: "/staff/kpi/", label: "KPIs", Icon: ChartColumn, roles: ["super_admin", "dean", "dept_admin", "project_coordinator"] },
      { href: "/staff/log/", label: "Activity log", Icon: History, roles: ["super_admin", "dean", "dept_admin", "project_coordinator"] },
      { href: "/staff/programmes/", label: "Programmes", Icon: CalendarRange, roles: ["super_admin", "dean", "dept_admin", "project_coordinator"] },
      { href: "/staff/phases/", label: "Phases and submissions", Icon: CalendarClock, roles: ["super_admin", "dept_admin", "project_coordinator"] },
      { href: "/staff/settings/", label: "Settings", Icon: Settings, roles: ["super_admin"] },
    ],
  },
  {
    title: "You",
    items: [
      { href: "/staff/profile/", label: "Your profile", Icon: UserRound, roles: "all" },
      { href: "/staff/feedback/", label: "Feedback", Icon: MessageSquareHeart, roles: "all" },
      { href: "/staff/help/", label: "Help", Icon: CircleHelp, roles: "all" },
    ],
  },
];

function NavLinks({ roles, onNavigate }: { roles: Role[]; onNavigate?: () => void }) {
  const pathname = usePathname();
  const held = new Set(roles.map((role) => role.role));
  return (
    <div className="grid gap-5">
      {NAV.map((section) => {
        const items = section.items.filter((item) => item.roles === "all" || item.roles.some((role) => held.has(role)));
        if (items.length === 0) return null;
        return (
          <div key={section.title}>
            <p className="px-4 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.2em] text-white/45">{section.title}</p>
            <ul className="grid gap-0.5">
              {items.map(({ href, label, Icon, also, highlight }) => {
                const active = isActive(pathname, href, also);
                const look = active
                  ? "bg-white text-navy-900"
                  : highlight
                    ? "bg-brand-500/15 text-white ring-1 ring-inset ring-brand-400/60 hover:bg-brand-500/25"
                    : "text-white/75 hover:bg-white/10 hover:text-white";
                return (
                  <li key={href}>
                    <Link
                      href={href}
                      onClick={onNavigate}
                      aria-current={active ? "page" : undefined}
                      className={`flex min-h-10 items-center gap-3 rounded-full px-4 text-sm font-semibold transition ${look}`}
                    >
                      <Icon aria-hidden="true" className={`size-4 ${active || highlight ? "text-brand-400" : ""}`} />
                      {label}
                      {highlight && !active && (
                        <span className="ml-auto rounded-full bg-brand-500 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-white">Marking</span>
                      )}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

function Account({ me, active, onChoose }: { me: Me; active: Role | null; onChoose: (role: Role) => void }) {
  const { signOut } = useAuth();
  const roles = me.person.roles;
  return (
    <div className="border-t border-white/10 pt-4">
      <p className="truncate text-sm font-semibold text-white">{me.person.name}</p>
      <p className="truncate text-xs text-white/60">{me.person.email}</p>
      {roles.length > 1 && active ? (
        <label className="mt-3 block">
          <span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-white/45">Acting as</span>
          <select
            value={active.id}
            onChange={(event) => {
              const next = roles.find((role) => role.id === event.target.value);
              if (next) onChoose(next);
            }}
            className="mt-1 block min-h-10 w-full rounded-xl bg-white/10 px-3 text-xs font-semibold text-white ring-1 ring-inset ring-white/15"
          >
            {roles.map((role) => (
              <option key={role.id} value={role.id} className="text-ink">
                {roleLabel(role)}
              </option>
            ))}
          </select>
        </label>
      ) : (
        <p className="mt-2 text-[11px] font-semibold uppercase tracking-wider text-brand-300">{active ? roleLabel(active) : "No role yet"}</p>
      )}
      <button
        type="button"
        onClick={signOut}
        className="mt-3 inline-flex min-h-9 items-center gap-2 rounded-full px-3 text-xs font-semibold text-white/80 ring-1 ring-inset ring-white/15 transition hover:bg-white/10 hover:text-white"
      >
        <LogOut aria-hidden="true" className="size-3.5" />
        Sign out
      </button>
    </div>
  );
}

function StaffShell({ me, children }: { me: Me; children: ReactNode }) {
  const roles = me.person.roles;
  // StaffShell renders only after sign-in, in the browser, so the remembered choice can be read at once.
  const [chosenId, setChosenId] = useState(() => rememberedRole(roles)?.id ?? null);
  const active = roles.find((role) => role.id === chosenId) ?? roles[0] ?? null;
  const [menuOpen, setMenuOpen] = useState(false);
  const choose = (role: Role) => {
    rememberRole(role);
    setChosenId(role.id);
  };

  return (
    <ActiveRoleContext.Provider value={active}>
      <div className="min-h-screen">
        <a href="#main" className="sr-only z-50 rounded-full bg-white px-4 py-2 text-sm font-semibold text-navy-900 focus:not-sr-only focus:fixed focus:left-4 focus:top-4">
          Skip to content
        </a>

        {/* Sidebar, large screens: it never moves with the page; only its link list scrolls on short screens. */}
        <aside className="bg-grid fixed inset-y-0 left-0 z-30 hidden h-dvh w-64 flex-col bg-navy-950 py-5 lg:flex">
          <div className="shrink-0 px-4">
            <Link href="/staff/" className="block rounded-2xl bg-white px-3 py-2.5" aria-label="KIET Projects staff home">
              <KietLogo className="h-9 w-auto" priority />
            </Link>
            <div className="mt-5 flex items-start justify-between gap-2 px-2">
              <div>
                <Wordmark light />
                <p className="mt-1 text-[11px] font-semibold uppercase tracking-[0.2em] text-white/45">Staff</p>
              </div>
              <Bell href="/staff/notifications/" light />
            </div>
          </div>
          <nav aria-label="Staff" className="sidebar-scroll mt-6 min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-4">
            <NavLinks roles={roles} />
          </nav>
          <div className="shrink-0 px-4">
            <Account me={me} active={active} onChoose={choose} />
          </div>
        </aside>

        {/* Top bar and drop-down menu, below lg */}
        {/* Stuck to the top except on short screens (a phone turned sideways), where it would hide too much of the page. */}
        <header className="sticky top-0 z-30 bg-navy-950 lg:hidden [@media(max-height:500px)]:static">
          <div className="flex h-14 items-center justify-between gap-3 px-4">
            <Link href="/staff/" onClick={() => setMenuOpen(false)} aria-label="KIET Projects staff home">
              <Wordmark light />
            </Link>
            <div className="flex items-center">
            <Bell href="/staff/notifications/" light />
            <button
              type="button"
              onClick={() => setMenuOpen((open) => !open)}
              aria-expanded={menuOpen}
              aria-controls="staff-menu"
              aria-label={menuOpen ? "Close menu" : "Open menu"}
              className="inline-flex size-11 items-center justify-center rounded-full text-white transition hover:bg-white/10"
            >
              {menuOpen ? <X aria-hidden="true" className="size-5" /> : <Menu aria-hidden="true" className="size-5" />}
            </button>
            </div>
          </div>
          <div id="staff-menu" hidden={!menuOpen} className="max-h-[calc(100dvh-3.5rem)] overflow-y-auto border-t border-white/10 px-4 pb-5 pt-3">
            <nav aria-label="Staff">
              <NavLinks roles={roles} onNavigate={() => setMenuOpen(false)} />
            </nav>
            <div className="mt-4">
              <Account me={me} active={active} onChoose={choose} />
            </div>
          </div>
        </header>

        <main id="main" className="min-w-0 lg:pl-64">
          <MarkingBanner />
          <GuideAbsenceAlert />
          <div className="mx-auto max-w-6xl animate-fade-up px-4 py-6 sm:px-6 lg:px-10 lg:py-10">{children}</div>
        </main>
      </div>
    </ActiveRoleContext.Provider>
  );
}
