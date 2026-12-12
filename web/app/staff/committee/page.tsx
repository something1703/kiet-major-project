"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ChevronLeft, Plus, Search, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatusPill } from "@/components/bank/BankList";
import { SignedIn } from "@/components/SignedIn";
import { useReason } from "@/components/useReason";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { Committee, RoleName } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { KIND_LABEL } from "@/lib/committees";
import { useQuery } from "@/lib/use-query";

const MEMBER_GIVERS: RoleName[] = ["super_admin", "dean", "dept_admin"];

/** One committee (Phase 2 steps 1 and 3): its members and, for a Mini steering committee, its problem pool. */
export default function CommitteePage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <CommitteeView />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function CommitteeView() {
  const id = useSearchParams().get("id");
  const committee = useQuery(id ? `committee-${id}` : null, () => api.committee(id ?? ""));
  if (!id) return <Notice tone="error">No committee was chosen. Go back to Committees and choose one.</Notice>;
  if (committee.error)
    return (
      <Notice tone="error" action={<ButtonLink href="/staff/committees/" size="sm">Back to committees</ButtonLink>}>
        {committee.error}
      </Notice>
    );
  if (!committee.data) return <Loading />;
  return <Details committee={committee.data} reload={committee.reload} />;
}

function Details({ committee, reload }: { committee: Committee; reload: () => void }) {
  const me = useMe();
  const canGive = me.person.roles.some((role) => MEMBER_GIVERS.includes(role.role));
  const [done, setDone] = useState<string | null>(null);
  const { ask, dialog } = useReason(reload);
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(committee.name);
  const [domain, setDomain] = useState(committee.domain ?? "");
  return (
    <>
      <Link href="/staff/committees/" className="mb-4 inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:underline">
        <ChevronLeft aria-hidden="true" className="size-4" /> Committees
      </Link>
      <PageHeader
        eyebrow={`${committee.department} · ${KIND_LABEL[committee.kind]}`}
        title={committee.name}
        description={committee.domain ?? undefined}
        actions={
          canGive && !renaming && (
            <Button variant="secondary" onClick={() => setRenaming(true)}>
              Rename
            </Button>
          )
        }
      />
      <div className="space-y-6">
        <div aria-live="polite">{done && <Notice tone="success">{done}</Notice>}</div>
        {renaming && (
          <form
            className="grid items-end gap-3 rounded-3xl bg-white p-5 ring-1 ring-line sm:grid-cols-[1fr_1fr_auto_auto]"
            onSubmit={(event) => {
              event.preventDefault();
              ask({
                title: "Rename this committee?",
                explanation: `${name.trim()}${domain.trim() ? ` · ${domain.trim()}` : ""}`,
                confirm: "Save",
                run: async (reason) => {
                  await api.changeCommittee(committee.id, { name: name.trim(), domain: domain.trim() || null, reason });
                  setRenaming(false);
                  setDone("Saved.");
                },
              });
            }}
          >
            <Field id="committee-name" label="Name">
              <Input id="committee-name" required minLength={3} maxLength={160} value={name} onChange={(event) => setName(event.target.value)} />
            </Field>
            <Field id="committee-domain" label="Domain" optional>
              <Input id="committee-domain" maxLength={200} value={domain} onChange={(event) => setDomain(event.target.value)} />
            </Field>
            <Button type="submit">Save</Button>
            <Button variant="ghost" onClick={() => setRenaming(false)}>
              Cancel
            </Button>
          </form>
        )}
        <Panel title="Members" id="members" description="Members review the pool and the student topics sent to this committee, and mentor its teams.">
          {committee.members.length === 0 ? (
            <p className="text-sm text-muted">No members yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {committee.members.map((member) => (
                <li key={member.role_id} className="flex items-center justify-between gap-3 py-3 first:pt-0">
                  <span>
                    <Link href={`/staff/person/?id=${member.person_id}`} className="font-semibold text-navy-900 hover:text-brand-600 hover:underline">
                      {member.name}
                    </Link>
                    {member.department && <span className="ml-2 text-sm text-muted">{member.department}</span>}
                  </span>
                  {canGive && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        ask({
                          title: `Remove ${member.name}?`,
                          explanation: "They stop seeing this committee's pool, topics and teams.",
                          confirm: "Remove",
                          tone: "danger",
                          run: async (reason) => {
                            await api.revokeRole(member.role_id, reason);
                            setDone(`${member.name} removed.`);
                          },
                        })
                      }
                    >
                      <X aria-hidden="true" className="size-4" /> Remove
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {canGive && (
            <AddMember
              committee={committee}
              onAdded={(name) => {
                setDone(`${name} added.`);
                reload();
              }}
            />
          )}
        </Panel>
        {committee.kind === "steering" && <Pool committee={committee} />}
      </div>
      {dialog}
    </>
  );
}

function AddMember({ committee, onAdded }: { committee: Committee; onAdded: (name: string) => void }) {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const results = useQuery(search.length >= 2 ? `faculty-${search}` : null, () => api.facultyChoices(search));
  const options = (results.data ?? []).filter((person) => !committee.members.some((member) => member.person_id === person.id));

  async function add(personId: string, name: string) {
    setError(null);
    try {
      await api.assignRole({ person_id: personId, role: "committee_member", scope_type: "committee", scope_id: committee.id, programme: committee.programme });
      setTyped("");
      setSearch("");
      onAdded(name);
    } catch (failure) {
      setError(errorMessage(failure));
    }
  }

  return (
    <div className="mt-5 rounded-2xl bg-surface p-4">
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setSearch(typed.trim());
        }}
      >
        <Field id="member-search" label="Add a member" className="flex-1">
          <div className="relative">
            <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <Input id="member-search" type="search" value={typed} onChange={(event) => setTyped(event.target.value)} className="pl-10" placeholder="Name or employee number" />
          </div>
        </Field>
        <Button type="submit" variant="dark" disabled={typed.trim().length < 2}>
          Find
        </Button>
      </form>
      {search.length >= 2 && results.data && (
        <ul className="mt-3 divide-y divide-line rounded-2xl bg-white ring-1 ring-line">
          {options.length === 0 ? (
            <li className="px-4 py-3 text-sm text-muted">No one else matches “{search}”.</li>
          ) : (
            options.map((person) => (
              <li key={person.id}>
                <button type="button" onClick={() => void add(person.id, person.name)} className="flex min-h-11 w-full items-center justify-between px-4 py-2 text-left text-sm hover:bg-surface">
                  <span className="font-semibold text-ink">{person.name}</span>
                  <span className="inline-flex items-center gap-1 text-brand-600">
                    {person.department}
                    {person.employee_no && ` · staff no. ${person.employee_no}`} <Plus aria-hidden="true" className="size-4" /> Add
                  </span>
                </button>
              </li>
            ))
          )}
        </ul>
      )}
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
    </div>
  );
}

/** The committee's problem pool (Mini guidelines): its Mini bank entries, and the student topics sent to it. */
function Pool({ committee }: { committee: Committee }) {
  const entries = useQuery(`pool-${committee.id}`, () => api.bank({ committee: committee.id, limit: 100 }));
  return (
    <Panel
      title="Problem pool"
      id="pool"
      description="Problem statements teams choose from, and the topics students propose to this committee."
      actions={
        <ButtonLink href="/staff/bank/edit/" size="sm" variant="secondary">
          <Plus aria-hidden="true" className="size-4" /> Add a problem
        </ButtonLink>
      }
    >
      {entries.error && <Notice tone="error">{entries.error}</Notice>}
      {entries.loading && !entries.data && <Loading />}
      {entries.data &&
        (entries.data.items.length === 0 ? (
          <EmptyState title="The pool is empty">Add a Mini Project problem and choose this committee in the form.</EmptyState>
        ) : (
          <ul className="divide-y divide-line">
            {entries.data.items.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0">
                <span className="min-w-0">
                  <Link href={`/staff/bank/entry/?id=${entry.id}`} className="font-semibold text-navy-900 hover:text-brand-600 hover:underline">
                    {entry.title}
                  </Link>
                  <span className="block text-xs text-muted">
                    {entry.code} · {entry.source === "student" ? "Student topic" : "Pool problem"}
                    {entry.proposed_by && ` · ${entry.proposed_by}`}
                  </span>
                </span>
                <span className="flex gap-2">
                  {entry.source === "student" && <Pill tone="sky">Student</Pill>}
                  <StatusPill status={entry.status} />
                </span>
              </li>
            ))}
          </ul>
        ))}
    </Panel>
  );
}
