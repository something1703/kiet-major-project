"use client";

import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { RoleName } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { KIND_LABEL } from "@/lib/committees";
import { count } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const EDITORS: RoleName[] = ["super_admin", "dean", "dept_admin"];

/** Committees (Phase 2 step 1): Mini domain steering committees and the Major Department Project Committee. */
export default function CommitteesPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Committees />
      </AppShell>
    </SignedIn>
  );
}

function Committees() {
  const me = useMe();
  const editor = me.person.roles.some((role) => EDITORS.includes(role.role));
  const committees = useQuery("committees", () => api.committees());
  return (
    <>
      <PageHeader
        eyebrow="Mentoring"
        title="Committees"
        description="Mini Projects are guided by domain steering committees; the Department Project Committee approves Major Project ideas students propose (§6.6)."
      />
      <div className="space-y-8">
        {committees.error && <Notice tone="error">{committees.error}</Notice>}
        {committees.loading && !committees.data && <Loading />}
        {committees.data &&
          (committees.data.length === 0 ? (
            <EmptyState title="No committees yet">{editor ? "Add the first one below." : "Your department admin or Dean sets them up."}</EmptyState>
          ) : (
            <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {committees.data.map((committee) => (
                <li key={committee.id}>
                  <Link
                    href={`/staff/committee/?id=${committee.id}`}
                    className="flex h-full flex-col rounded-3xl bg-white p-6 ring-1 ring-line transition hover:-translate-y-0.5 hover:shadow-lg hover:shadow-navy-900/5 hover:ring-navy-900/20"
                  >
                    <span className="flex flex-wrap gap-2">
                      <Pill tone={committee.programme === "mini" ? "sky" : "navy"}>{committee.department}</Pill>
                      <Pill>{KIND_LABEL[committee.kind]}</Pill>
                    </span>
                    <span className="mt-4 font-display text-lg font-bold text-navy-900">{committee.name}</span>
                    {committee.domain && <span className="text-sm text-muted">{committee.domain}</span>}
                    <span className="mt-4 text-sm text-ink">
                      {committee.members.length ? committee.members.map((member) => member.name).join(", ") : "No members yet"}
                    </span>
                    {committee.kind === "steering" && <span className="mt-2 text-xs font-semibold text-muted">{count(committee.pool, "approved problem")} in its pool</span>}
                  </Link>
                </li>
              ))}
            </ul>
          ))}
        {editor && <NewCommittee onAdded={committees.reload} />}
      </div>
    </>
  );
}

function NewCommittee({ onAdded }: { onAdded: () => void }) {
  const departments = useQuery("departments", api.departments);
  const [values, setValues] = useState({ department_id: "", kind: "steering", domain: "", name: "" });
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const set = (next: Partial<typeof values>) => setValues((current) => ({ ...current, ...next }));

  async function add(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      const created = await api.createCommittee({
        department_id: Number(values.department_id),
        programme: values.kind === "steering" ? "mini" : "major",
        kind: values.kind,
        domain: values.domain.trim() || null,
        name: values.name.trim(),
      });
      setDone(`${created.name} added. Open it to add members.`);
      setValues({ ...values, domain: "", name: "" });
      onAdded();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <Panel title="Add a committee" id="new-committee">
      <form onSubmit={add} className="space-y-4">
        <div className="grid gap-4 md:grid-cols-4">
          <Field id="committee-department" label="Department">
            <Select id="committee-department" required value={values.department_id} onChange={(event) => set({ department_id: event.target.value })}>
              <option value="" disabled>
                Choose
              </option>
              {departments.data
                ?.filter((department) => department.active)
                .map((department) => (
                  <option key={department.id} value={department.id}>
                    {department.code}
                  </option>
                ))}
            </Select>
          </Field>
          <Field id="committee-kind" label="Kind">
            <Select id="committee-kind" value={values.kind} onChange={(event) => set({ kind: event.target.value })}>
              <option value="steering">Mini steering committee</option>
              <option value="department_project">Department Project Committee (Major)</option>
            </Select>
          </Field>
          <Field id="committee-name" label="Name">
            <Input id="committee-name" required minLength={3} maxLength={160} value={values.name} onChange={(event) => set({ name: event.target.value })} />
          </Field>
          <Field id="committee-domain" label="Domain" optional>
            <Input id="committee-domain" maxLength={200} value={values.domain} onChange={(event) => set({ domain: event.target.value })} placeholder="Machine learning" />
          </Field>
        </div>
        <div aria-live="polite">{done && <Notice tone="success">{done}</Notice>}</div>
        {error && <Notice tone="error">{error}</Notice>}
        <Button type="submit" pending={pending}>
          Add committee
        </Button>
      </form>
    </Panel>
  );
}
