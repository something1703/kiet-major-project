"use client";

import Link from "next/link";
import { useState } from "react";
import { Search } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { Person } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { count } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/** People (Phase 1 step 8): everyone the signed-in staff member may see; the server limits the list to their scope. */
export default function PeoplePage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <People />
      </AppShell>
    </SignedIn>
  );
}

const PAGE = 50;

function People() {
  const me = useMe();
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
  const [typed, setTyped] = useState("");
  const [filters, setFilters] = useState({ q: "", kind: "", department: "" });
  const [page, setPage] = useState(0);
  const departments = useQuery(superAdmin ? "departments" : null, api.departments);
  const people = useQuery(JSON.stringify({ ...filters, page }), () =>
    api.people({
      q: filters.q || undefined,
      kind: filters.kind || undefined,
      department: filters.department ? Number(filters.department) : undefined,
      limit: PAGE,
      offset: page * PAGE,
    }),
  );

  function change(next: Partial<typeof filters>) {
    setFilters((current) => ({ ...current, ...next }));
    setPage(0);
  }

  const total = people.data?.total ?? 0;
  const filtered = Boolean(filters.q || filters.kind || filters.department);
  return (
    <>
      <PageHeader eyebrow="Directory" title="People" description={superAdmin ? "Everyone in the portal." : "Everyone in your departments and sections."} />

      <form
        role="search"
        className="mb-6 grid items-end gap-3 rounded-3xl bg-white p-4 ring-1 ring-line sm:grid-cols-[1fr_auto_auto_auto] sm:p-5"
        onSubmit={(event) => {
          event.preventDefault();
          change({ q: typed.trim() });
        }}
      >
        <Field id="people-q" label="Name, email, roll or employee number">
          <div className="relative">
            <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <Input id="people-q" type="search" value={typed} onChange={(event) => setTyped(event.target.value)} className="pl-10" />
          </div>
        </Field>
        <Field id="people-kind" label="Kind">
          <Select id="people-kind" value={filters.kind} onChange={(event) => change({ kind: event.target.value })}>
            <option value="">Everyone</option>
            <option value="student">Students</option>
            <option value="faculty">Faculty</option>
          </Select>
        </Field>
        {superAdmin ? (
          <Field id="people-department" label="Department">
            <Select id="people-department" value={filters.department} onChange={(event) => change({ department: event.target.value })}>
              <option value="">All</option>
              {departments.data?.map((department) => (
                <option key={department.id} value={department.id}>
                  {department.code}
                </option>
              ))}
            </Select>
          </Field>
        ) : (
          <span className="hidden sm:block" />
        )}
        <Button type="submit" variant="dark">
          Search
        </Button>
      </form>

      <div aria-live="polite">
        {people.error && (
          <Notice tone="error" action={<Button size="sm" variant="secondary" onClick={people.reload}>Try again</Button>}>
            {people.error}
          </Notice>
        )}
        {people.loading && !people.data && <Loading />}
        {people.data && (
          <>
            <p className="mb-3 text-sm font-semibold text-muted">{count(total, "person", "people")}</p>
            {people.data.items.length === 0 ? (
              <EmptyState title={filtered ? "No one matches" : "No one here yet"}>
                {filtered ? "Try fewer words, or clear the filters." : "Import students and staff from Excel on the Imports page."}
              </EmptyState>
            ) : (
              <PeopleList people={people.data.items} />
            )}
            {total > PAGE && (
              <nav aria-label="Pages" className="mt-5 flex flex-wrap items-center gap-3 text-sm">
                <Button size="sm" variant="secondary" disabled={page === 0} onClick={() => setPage((n) => n - 1)}>
                  Previous
                </Button>
                <span className="tabular text-muted">
                  {page * PAGE + 1}–{Math.min(total, (page + 1) * PAGE)} of {total.toLocaleString("en-IN")}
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

function number(person: Person) {
  return person.kind === "student" ? person.roll_no : person.employee_no;
}

function KindPill({ person }: { person: Person }) {
  if (!person.active) return <Pill tone="red">Inactive</Pill>;
  return person.kind === "student" ? <Pill tone="sky">Student</Pill> : <Pill tone="navy">Faculty</Pill>;
}

/** A table on wide screens, cards on phones (ui-ux §8: large tables have a card view on phones). */
function PeopleList({ people }: { people: Person[] }) {
  return (
    <>
      <div className="hidden md:block">
        <TableFrame label="People">
          <thead>
            <tr>
              <th scope="col" className={thClass}>Name</th>
              <th scope="col" className={thClass}>Number</th>
              <th scope="col" className={thClass}>Department</th>
              <th scope="col" className={thClass}>Section</th>
              <th scope="col" className={thClass}>Kind</th>
            </tr>
          </thead>
          <tbody>
            {people.map((person) => (
              <tr key={person.id} className="hover:bg-surface/60">
                <td className={tdClass}>
                  <Link href={`/staff/person/?id=${person.id}`} className="font-semibold text-navy-900 underline-offset-4 hover:text-brand-600 hover:underline">
                    {person.name}
                  </Link>
                </td>
                <td className={`${tdClass} tabular text-muted`}>{number(person) ?? "—"}</td>
                <td className={tdClass}>{person.department ?? "—"}</td>
                <td className={tdClass}>{person.batch && person.section ? `${person.batch} · ${person.section}` : "—"}</td>
                <td className={tdClass}>
                  <KindPill person={person} />
                </td>
              </tr>
            ))}
          </tbody>
        </TableFrame>
      </div>
      <ul className="space-y-3 md:hidden">
        {people.map((person) => (
          <li key={person.id}>
            <Link href={`/staff/person/?id=${person.id}`} className="block rounded-2xl bg-white p-4 ring-1 ring-line">
              <span className="flex items-center justify-between gap-3">
                <span className="font-semibold text-navy-900">{person.name}</span>
                <KindPill person={person} />
              </span>
              <span className="mt-1 block text-sm text-muted">
                {[number(person), person.department, person.section && `Section ${person.section}`].filter(Boolean).join(" · ")}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
