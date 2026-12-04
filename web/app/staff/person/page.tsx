"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ChevronLeft, Mail, Phone, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { LogEntries } from "@/components/LogEntries";
import { ReasonDialog } from "@/components/ReasonDialog";
import { SignedIn } from "@/components/SignedIn";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { PersonDetail, Role, RoleName } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { ROLE_NAMES, roleLabel } from "@/lib/roles";
import { useQuery } from "@/lib/use-query";

/** One person (Phase 1 step 8). The id comes from the query string: a static export has no dynamic routes. */
export default function PersonPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <PersonView />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function PersonView() {
  const id = useSearchParams().get("id");
  const person = useQuery(id ? `person-${id}` : null, () => api.person(id ?? ""));
  if (!id) return <Notice tone="error">No person was chosen. Go back to People and choose someone.</Notice>;
  if (person.error) {
    return (
      <Notice tone="error" action={<ButtonLink href="/staff/people/" size="sm">Back to People</ButtonLink>}>
        {person.error}
      </Notice>
    );
  }
  if (!person.data) return <Loading />;
  return <PersonDetails person={person.data} reload={person.reload} />;
}

const STAFF_EDITORS: RoleName[] = ["super_admin", "dean", "dept_admin", "project_coordinator"];

function PersonDetails({ person, reload }: { person: PersonDetail; reload: () => void }) {
  const me = useMe();
  const held = new Set(me.person.roles.map((role) => role.role));
  const canAssign = STAFF_EDITORS.some((role) => held.has(role));
  const canReadLog = STAFF_EDITORS.some((role) => held.has(role));
  const [removing, setRemoving] = useState<Role | null>(null);
  // The latest change on this page, in words; replaced by the next one so it never describes an older state.
  const [done, setDone] = useState<string | null>(null);
  const changed = (message: string) => {
    setDone(message);
    reload();
  };
  const number = person.kind === "student" ? person.roll_no : person.employee_no;
  const facts = [number, person.department, person.batch && person.section && `${person.batch} · ${person.section}`].filter(Boolean).join(" · ");

  return (
    <>
      <Link href="/staff/people/" className="mb-4 inline-flex min-h-9 items-center gap-1 text-sm font-semibold text-navy-800 hover:text-brand-600">
        <ChevronLeft aria-hidden="true" className="size-4" />
        People
      </Link>
      <PageHeader
        eyebrow={person.kind === "student" ? "Student" : "Staff"}
        title={person.name}
        description={
          <span className="flex flex-wrap items-center gap-2">
            {facts}
            {!person.active && <Pill tone="red">Inactive</Pill>}
          </span>
        }
      />

      {done && (
        <div className="mb-6">
          <Notice tone="success">{done}</Notice>
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-[1fr_1.2fr]">
        <Panel title="Contact" id="contact" description={person.email ? "Views of contact details are recorded in the activity log." : undefined}>
          {person.email ? (
            <ul className="space-y-2">
              <li>
                <a href={`mailto:${person.email}`} className="flex min-h-11 items-center gap-3 rounded-2xl bg-surface px-4 text-sm font-semibold text-navy-900 hover:bg-brand-50">
                  <Mail aria-hidden="true" className="size-4 text-brand-600" />
                  <span className="truncate">{person.email}</span>
                </a>
              </li>
              {person.phone && (
                <li>
                  <a href={`tel:${person.phone}`} className="flex min-h-11 items-center gap-3 rounded-2xl bg-surface px-4 text-sm font-semibold text-navy-900 hover:bg-brand-50">
                    <Phone aria-hidden="true" className="size-4 text-brand-600" />
                    {person.phone}
                  </a>
                </li>
              )}
            </ul>
          ) : (
            <p className="text-sm text-muted">You can&apos;t see this person&apos;s contact details.</p>
          )}
        </Panel>

        {person.kind !== "student" && (
          <Panel title="Roles" id="roles">
            {person.roles.length === 0 ? (
              <p className="text-sm text-muted">No roles yet.</p>
            ) : (
              <ul className="space-y-2">
                {person.roles.map((role) => (
                  <li key={role.id} className="flex flex-wrap items-center gap-3 rounded-2xl bg-surface px-4 py-2.5">
                    <ShieldCheck aria-hidden="true" className="size-4 text-navy-700" />
                    <span className="flex-1 text-sm font-semibold text-navy-900">{roleLabel(role)}</span>
                    {canAssign && (
                      <Button size="sm" variant="ghost" onClick={() => setRemoving(role)}>
                        Remove
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
            {canAssign && person.active && <GiveRole person={person} onGiven={changed} />}
          </Panel>
        )}
      </div>

      {canReadLog && <PersonActivity key={person.roles.map((role) => role.id).join()} personId={person.id} />}

      <ReasonDialog
        open={removing !== null}
        title="Remove this role?"
        explanation={removing ? `${person.name} will no longer be ${roleLabel(removing)}. This takes effect at once.` : ""}
        confirmLabel="Remove role"
        tone="danger"
        onClose={() => setRemoving(null)}
        onConfirm={async (reason) => {
          if (!removing) return;
          await api.revokeRole(removing.id, reason);
          changed(`${person.name} is no longer ${roleLabel(removing)}.`);
        }}
      />
    </>
  );
}

// Roles given here, and where. Mentors, committee members and panel judges are given with their teams, committees and
// panels in later phases. The server decides in the end; this only avoids offering choices that would be refused.
const SCOPE_OF: Partial<Record<RoleName, "university" | "department" | "section">> = {
  super_admin: "university",
  dean: "department",
  dept_admin: "department",
  project_coordinator: "department",
  class_coordinator: "section",
  judge: "department",
};
const GRANTABLE: Partial<Record<RoleName, RoleName[]>> = {
  dean: ["judge"],
  dept_admin: ["project_coordinator", "class_coordinator", "judge"],
  project_coordinator: ["judge"],
};

function GiveRole({ person, onGiven }: { person: PersonDetail; onGiven: (message: string) => void }) {
  const me = useMe();
  const held = me.person.roles;
  const superAdmin = held.some((role) => role.role === "super_admin");
  const offered = (Object.keys(SCOPE_OF) as RoleName[]).filter((role) => superAdmin || held.some((mine) => GRANTABLE[mine.role]?.includes(role)));
  const [role, setRole] = useState<RoleName | "">("");
  const [department, setDepartment] = useState("");
  const [section, setSection] = useState("");
  const [programme, setProgramme] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const departments = useQuery("departments", api.departments);
  const sections = useQuery(department && role === "class_coordinator" ? `sections-${department}` : null, () => api.sections(Number(department)));

  if (offered.length === 0) return null;
  const scope = role ? SCOPE_OF[role] : undefined;
  const ready = role && (scope === "university" || (scope === "department" && department) || (scope === "section" && section));

  async function give(event: React.FormEvent) {
    event.preventDefault();
    if (!role || !ready) return;
    setPending(true);
    setError(null);
    try {
      await api.assignRole({
        person_id: person.id,
        role,
        scope_type: scope ?? "department",
        scope_id: scope === "university" ? null : scope === "section" ? section : department,
        programme: programme === "mini" || programme === "major" ? programme : null,
      });
      setRole("");
      onGiven(`${person.name} is now ${ROLE_NAMES[role].toLowerCase()}.`);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={give} className="mt-6 border-t border-line pt-5">
      <h3 className="font-display text-base font-bold text-navy-900">Give a role</h3>
      <div className="mt-3 grid gap-4 sm:grid-cols-2">
        <Field id="role" label="Role">
          <Select id="role" value={role} onChange={(event) => setRole(event.target.value as RoleName | "")}>
            <option value="">Choose…</option>
            {offered.map((name) => (
              <option key={name} value={name}>
                {ROLE_NAMES[name]}
              </option>
            ))}
          </Select>
        </Field>
        {scope && scope !== "university" && (
          <Field id="role-department" label="Department">
            <Select
              id="role-department"
              value={department}
              onChange={(event) => {
                setDepartment(event.target.value);
                setSection("");
              }}
            >
              <option value="">Choose…</option>
              {departments.data?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} · {item.name}
                </option>
              ))}
            </Select>
          </Field>
        )}
        {scope === "section" && department && (
          <Field id="role-section" label="Section">
            <Select id="role-section" value={section} onChange={(event) => setSection(event.target.value)}>
              <option value="">Choose…</option>
              {sections.data?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </Select>
          </Field>
        )}
        {role === "project_coordinator" && (
          <Field id="role-programme" label="Programme">
            <Select id="role-programme" value={programme} onChange={(event) => setProgramme(event.target.value)}>
              <option value="">Both Major and Mini</option>
              <option value="major">Major only</option>
              <option value="mini">Mini only</option>
            </Select>
          </Field>
        )}
      </div>
      <Button type="submit" className="mt-4" disabled={!ready} pending={pending}>
        Give role
      </Button>
      {error && (
        <div className="mt-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
    </form>
  );
}

function PersonActivity({ personId }: { personId: string }) {
  const log = useQuery(`log-person-${personId}`, () => api.log({ person: personId, limit: 20 }));
  return (
    <section aria-labelledby="activity" className="mt-8">
      <h2 id="activity" className="mb-3 font-display text-lg font-bold text-navy-900">
        Recent activity about this person
      </h2>
      {log.error && <Notice tone="error">{log.error}</Notice>}
      {!log.data && !log.error && <Loading />}
      {log.data &&
        (log.data.items.length ? <LogEntries entries={log.data.items} /> : <p className="rounded-2xl bg-white p-4 text-sm text-muted ring-1 ring-line">Nothing recorded yet.</p>)}
    </section>
  );
}
