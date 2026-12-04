"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useState, type ReactNode } from "react";
import { LogOut, UserRound } from "lucide-react";
import type { Role, RoleName } from "@/lib/api/types";
import { useAuth, useMe } from "@/lib/auth/AuthProvider";
import { rememberRole, rememberedRole, roleLabel } from "@/lib/roles";

const ActiveRoleContext = createContext<Role | null>(null);

/** The role the staff area is acting as (null for students, or staff without a role yet). */
export function useActiveRole(): Role | null {
  return useContext(ActiveRoleContext);
}

// Staff pages and the roles that use them (the server checks every request anyway; this only hides dead ends).
const STAFF_PAGES: { href: string; label: string; roles: RoleName[] | "all" }[] = [
  { href: "/staff/", label: "Home", roles: "all" },
  { href: "/staff/imports/", label: "Imports", roles: ["super_admin", "dept_admin"] },
];

function StaffNav({ roles }: { roles: Role[] }) {
  const pathname = usePathname();
  const held = new Set(roles.map((role) => role.role));
  const pages = STAFF_PAGES.filter((page) => page.roles === "all" || page.roles.some((role) => held.has(role)));
  if (pages.length < 2) return null;
  return (
    <nav aria-label="Staff pages" className="border-t border-navy-700">
      <ul className="mx-auto flex max-w-5xl gap-1 overflow-x-auto px-4 sm:px-6">
        {pages.map((page) => {
          const current = pathname === page.href || pathname + "/" === page.href;
          return (
            <li key={page.href}>
              <Link
                href={page.href}
                aria-current={current ? "page" : undefined}
                className={`flex min-h-11 items-center border-b-2 px-3 text-sm ${current ? "border-accent-500 font-semibold" : "border-transparent text-white/80 hover:text-white"}`}
              >
                {page.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** Top bar for every signed-in page (ui-ux §3 AppShell). Side and bottom navigation arrive with more pages. */
export function AppShell({ children }: { children: ReactNode }) {
  const me = useMe();
  const { signOut } = useAuth();
  const roles = me.person.roles;
  // AppShell renders only after sign-in, in the browser, so the remembered choice can be read at once.
  const [chosenId, setChosenId] = useState(() => rememberedRole(roles)?.id ?? null);
  const active = roles.find((role) => role.id === chosenId) ?? roles[0] ?? null;

  const home = me.person.kind === "student" ? "/" : "/staff/";
  return (
    <ActiveRoleContext.Provider value={active}>
      <header className="sticky top-0 z-10 bg-navy-900 text-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-3 px-4 py-2 sm:px-6">
          <Link href={home} className="flex min-h-11 items-center gap-2 font-semibold">
            <span aria-hidden="true" className="grid size-8 place-items-center rounded-input bg-accent-600 text-sm font-bold">K</span>
            KIET Projects
          </Link>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {roles.length > 1 && active && (
              <label className="flex items-center gap-2 text-sm">
                <span className="hidden sm:inline">Acting as</span>
                <select
                  value={active.id}
                  onChange={(event) => {
                    const next = roles.find((role) => role.id === event.target.value);
                    if (next) {
                      rememberRole(next);
                      setChosenId(next.id);
                    }
                  }}
                  className="min-h-11 max-w-[60vw] rounded-input bg-navy-700 px-3 text-sm text-white"
                >
                  {roles.map((role) => (
                    <option key={role.id} value={role.id}>
                      {roleLabel(role)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <Link href={me.person.kind === "student" ? "/profile/" : "/staff/profile/"} className="flex min-h-11 items-center gap-2 rounded-full px-3 text-sm hover:bg-navy-700">
              <UserRound aria-hidden="true" className="size-4" />
              <span className="max-w-40 truncate">{me.person.name}</span>
            </Link>
            <button type="button" onClick={signOut} className="flex min-h-11 items-center gap-2 rounded-full px-3 text-sm hover:bg-navy-700">
              <LogOut aria-hidden="true" className="size-4" />
              Sign out
            </button>
          </div>
        </div>
        {me.person.kind !== "student" && <StaffNav roles={roles} />}
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6 sm:px-6 lg:px-8">{children}</main>
    </ActiveRoleContext.Provider>
  );
}
