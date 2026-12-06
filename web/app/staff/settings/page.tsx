"use client";

import { useState } from "react";
import { CalendarDays, Lock, LockOpen, Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useReason } from "@/components/useReason";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { DepartmentSetting, Flag, PolicyValue, Term } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/** Super-admin settings (Phase 1 step 8). Every change asks for a reason and is in the activity log. */
export default function SettingsPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <PageHeader eyebrow="Super admin" title="Settings" description="Changes here affect every department. Each one asks for a reason and is kept in the activity log." />
        <div className="space-y-8">
          <FreezePanel />
          <DepartmentsPanel />
          <TermsPanel />
          <ValuesPanel />
          <FlagsPanel />
        </div>
      </AppShell>
    </SignedIn>
  );
}

function Failed({ error, retry }: { error: string; retry: () => void }) {
  return (
    <Notice tone="error" action={<Button size="sm" variant="secondary" onClick={retry}>Try again</Button>}>
      {error}
    </Notice>
  );
}

// ---------- Release freeze ----------

function FreezePanel() {
  const freeze = useQuery("freeze", api.freeze);
  const { ask, dialog } = useReason(freeze.reload);
  const on = freeze.data?.on;
  return (
    <Panel
      title="Release freeze"
      id="freeze"
      description="While it is on, new versions of the portal are not released to production and the server does not restart for updates. Use it for presentation and scoring days."
    >
      {freeze.error && <Failed error={freeze.error} retry={freeze.reload} />}
      {!freeze.data && !freeze.error && <Loading />}
      {freeze.data && (
        <div className="flex flex-wrap items-center gap-4">
          <span className={`flex size-12 items-center justify-center rounded-2xl ${on ? "bg-brand-50 text-brand-600" : "bg-surface text-navy-800"}`}>
            {on ? <Lock aria-hidden="true" className="size-5" /> : <LockOpen aria-hidden="true" className="size-5" />}
          </span>
          <div className="min-w-0 flex-1">
            <p className="font-semibold text-ink">{on ? "Releases are frozen" : "Releases are allowed"}</p>
            {on && freeze.data.reason && (
              <p className="mt-0.5 text-sm text-muted">
                {freeze.data.reason} · {freeze.data.by}
                {freeze.data.at ? `, ${formatDateTime(freeze.data.at)}` : ""}
              </p>
            )}
          </div>
          <Button
            variant={on ? "secondary" : "dark"}
            onClick={() =>
              ask({
                title: on ? "Allow releases again?" : "Freeze releases?",
                explanation: on
                  ? "Waiting releases will go to production within a few minutes."
                  : "No new version reaches production until the freeze is lifted. Staging still updates.",
                confirm: on ? "Lift the freeze" : "Freeze releases",
                run: (reason) => api.setFreeze(!on, reason),
              })
            }
          >
            {on ? "Lift the freeze" : "Freeze releases"}
          </Button>
        </div>
      )}
      {dialog}
    </Panel>
  );
}

// ---------- Departments ----------

function DepartmentsPanel() {
  const departments = useQuery("settings-departments", api.settingsDepartments);
  const { ask, dialog } = useReason(departments.reload);
  const [editing, setEditing] = useState<{ id: number; name: string } | null>(null);
  const [adding, setAdding] = useState({ code: "", name: "" });
  const [message, setMessage] = useState<{ tone: "error" | "success"; text: string } | null>(null);
  const [pending, setPending] = useState(false);

  async function add(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setMessage(null);
    try {
      const department = await api.createDepartment(adding.code.trim(), adding.name.trim());
      setMessage({ tone: "success", text: `Added ${department.code}. Import its sections, staff and students next.` });
      setAdding({ code: "", name: "" });
      departments.reload();
    } catch (failure) {
      setMessage({ tone: "error", text: errorMessage(failure) });
    } finally {
      setPending(false);
    }
  }

  function rename(department: DepartmentSetting, name: string) {
    ask({
      title: `Rename ${department.code}?`,
      explanation: `"${department.name}" becomes "${name}". The code stays ${department.code}, so team codes and imports are unaffected.`,
      confirm: "Rename",
      run: async (reason) => {
        await api.changeDepartment(department.id, { name, reason });
        setEditing(null);
      },
    });
  }

  return (
    <Panel title="Departments" id="departments" description="Departments are never deleted: an inactive one keeps its history and can be turned on again.">
      {departments.error && <Failed error={departments.error} retry={departments.reload} />}
      {!departments.data && !departments.error && <Loading />}
      {departments.data && (
        <TableFrame label="Departments" minWidth="min-w-[560px]">
          <thead>
            <tr>
              <th scope="col" className={thClass}>Code</th>
              <th scope="col" className={thClass}>Name</th>
              <th scope="col" className={`${thClass} text-right`}>People</th>
              <th scope="col" className={thClass}>State</th>
              <th scope="col" className={thClass}><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {departments.data.map((department) => (
              <tr key={department.id}>
                <td className={`${tdClass} font-semibold text-navy-900`}>{department.code}</td>
                <td className={tdClass}>
                  {editing?.id === department.id ? (
                    <form
                      className="flex flex-wrap gap-2"
                      onSubmit={(event) => {
                        event.preventDefault();
                        if (editing.name.trim().length >= 2) rename(department, editing.name.trim());
                      }}
                    >
                      <label className="sr-only" htmlFor={`name-${department.id}`}>New name</label>
                      <Input id={`name-${department.id}`} value={editing.name} onChange={(event) => setEditing({ id: department.id, name: event.target.value })} className="min-w-48 flex-1" />
                      <Button type="submit" size="sm" variant="dark">Save</Button>
                      <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
                    </form>
                  ) : (
                    department.name
                  )}
                </td>
                <td className={`${tdClass} tabular text-right`}>{department.people.toLocaleString("en-IN")}</td>
                <td className={tdClass}>{department.active ? <Pill tone="green">Active</Pill> : <Pill tone="slate">Inactive</Pill>}</td>
                <td className={`${tdClass} whitespace-nowrap text-right`}>
                  {editing?.id !== department.id && (
                    <>
                      <Button size="sm" variant="ghost" onClick={() => setEditing({ id: department.id, name: department.name })}>
                        Rename
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          ask({
                            title: department.active ? `Deactivate ${department.code}?` : `Turn ${department.code} on again?`,
                            explanation: department.active
                              ? "It stays in every record and report, but is no longer offered in imports and new teams."
                              : "It is offered again in imports and new teams.",
                            confirm: department.active ? "Deactivate" : "Turn on",
                            tone: department.active ? "danger" : "primary",
                            run: (reason) => api.changeDepartment(department.id, { active: !department.active, reason }),
                          })
                        }
                      >
                        {department.active ? "Deactivate" : "Turn on"}
                      </Button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </TableFrame>
      )}
      <form onSubmit={add} className="mt-6 grid items-end gap-3 border-t border-line pt-5 sm:grid-cols-[10rem_1fr_auto]">
        <Field id="new-code" label="Code">
          <Input id="new-code" placeholder="e.g. CSE-AI" value={adding.code} onChange={(event) => setAdding({ ...adding, code: event.target.value })} maxLength={16} />
        </Field>
        <Field id="new-name" label="Name">
          <Input id="new-name" placeholder="Full name of the department" value={adding.name} onChange={(event) => setAdding({ ...adding, name: event.target.value })} />
        </Field>
        <Button type="submit" variant="dark" pending={pending} disabled={!adding.code.trim() || adding.name.trim().length < 2}>
          <Plus aria-hidden="true" className="size-4" />
          Add department
        </Button>
      </form>
      {message && (
        <div className="mt-3">
          <Notice tone={message.tone}>{message.text}</Notice>
        </div>
      )}
      {dialog}
    </Panel>
  );
}

// ---------- Academic terms ----------

function TermsPanel() {
  const terms = useQuery("terms", api.terms);
  const { ask, dialog } = useReason(terms.reload);
  const [adding, setAdding] = useState({ name: "", starts: "", ends: "" });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function add(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await api.createTerm(adding.name.trim(), adding.starts, adding.ends);
      setAdding({ name: "", starts: "", ends: "" });
      terms.reload();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  const day = (iso: string) => new Date(`${iso}T00:00:00+05:30`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
  return (
    <Panel title="Academic terms" id="terms" description="The current term decides which semester each batch is in (for deadlines and change penalties).">
      {terms.error && <Failed error={terms.error} retry={terms.reload} />}
      {!terms.data && !terms.error && <Loading />}
      {terms.data && (
        <ul className="space-y-2">
          {terms.data.map((term: Term) => (
            <li key={term.id} className="flex flex-wrap items-center gap-3 rounded-2xl bg-surface px-4 py-3">
              <CalendarDays aria-hidden="true" className="size-4 text-navy-700" />
              <span className="font-semibold text-navy-900">{term.name}</span>
              <span className="text-sm text-muted">
                {day(term.starts_on)} – {day(term.ends_on)}
              </span>
              <span className="ml-auto">
                {term.current ? (
                  <Pill tone="green">Current</Pill>
                ) : (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      ask({
                        title: `Make ${term.name} the current term?`,
                        explanation: "Semesters, deadlines and change penalties are worked out from the current term.",
                        confirm: "Make current",
                        run: (reason) => api.makeTermCurrent(term.id, reason),
                      })
                    }
                  >
                    Make current
                  </Button>
                )}
              </span>
            </li>
          ))}
          {terms.data.length === 0 && <li className="text-sm text-muted">No terms yet. Add the running term below.</li>}
        </ul>
      )}
      <form onSubmit={add} className="mt-6 grid items-end gap-3 border-t border-line pt-5 sm:grid-cols-[1fr_auto_auto_auto]">
        <Field id="term-name" label="Name">
          <Input id="term-name" placeholder="e.g. 2027-28 Odd" value={adding.name} onChange={(event) => setAdding({ ...adding, name: event.target.value })} />
        </Field>
        <Field id="term-starts" label="Starts">
          <Input id="term-starts" type="date" value={adding.starts} onChange={(event) => setAdding({ ...adding, starts: event.target.value })} />
        </Field>
        <Field id="term-ends" label="Ends">
          <Input id="term-ends" type="date" value={adding.ends} onChange={(event) => setAdding({ ...adding, ends: event.target.value })} />
        </Field>
        <Button type="submit" variant="dark" pending={pending} disabled={adding.name.trim().length < 3 || !adding.starts || !adding.ends}>
          <Plus aria-hidden="true" className="size-4" />
          Add term
        </Button>
      </form>
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {dialog}
    </Panel>
  );
}

// ---------- Feature flags ----------

function FlagsPanel() {
  const flags = useQuery("flags", api.flags);
  const { ask, dialog } = useReason(flags.reload);
  return (
    <Panel title="Switches" id="flags" description="Features that KIET decides to turn on or off. The note you give is kept with the switch.">
      {flags.error && <Failed error={flags.error} retry={flags.reload} />}
      {!flags.data && !flags.error && <Loading />}
      {flags.data && (
        <ul className="divide-y divide-line">
          {flags.data.map((flag: Flag) => (
            <li key={flag.key} className="flex flex-wrap items-start gap-4 py-4 first:pt-0 last:pb-0">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-ink">{flag.description}</p>
                <p className="mt-0.5 text-xs text-muted">
                  {flag.key}
                  {flag.note ? ` · ${flag.note}` : ""}
                  {flag.updated_at ? ` · ${formatDateTime(flag.updated_at)}` : ""}
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={flag.enabled}
                aria-label={flag.description}
                onClick={() =>
                  ask({
                    title: flag.enabled ? "Turn this off?" : "Turn this on?",
                    explanation: flag.description,
                    confirm: flag.enabled ? "Turn off" : "Turn on",
                    run: (note) => api.setFlag(flag.key, !flag.enabled, note),
                  })
                }
                className={`relative inline-flex h-7 w-12 shrink-0 items-center rounded-full transition ${flag.enabled ? "bg-brand-600" : "bg-line"}`}
              >
                <span className={`inline-block size-5 rounded-full bg-white shadow transition ${flag.enabled ? "translate-x-6" : "translate-x-1"}`} />
              </button>
              <span className="w-8 pt-1 text-xs font-semibold text-muted">{flag.enabled ? "On" : "Off"}</span>
            </li>
          ))}
        </ul>
      )}
      {dialog}
    </Panel>
  );
}

// ---------- Policy values ----------

function ValuesPanel() {
  const values = useQuery("policy-values", api.policyValues);
  const { ask, dialog } = useReason(values.reload);
  return (
    <Panel title="Policy numbers and dates" id="values" description="Numbers and dates the policies set. Each change needs a reason and is kept in the activity log.">
      {values.error && <Failed error={values.error} retry={values.reload} />}
      {!values.data && !values.error && <Loading />}
      {values.data && (
        <ul className="divide-y divide-line">
          {values.data.map((item) => (
            <ValueRow
              key={`${item.key}-${item.updated_at}`}
              item={item}
              onSave={(value) =>
                ask({
                  title: "Change this setting?",
                  explanation: `${item.description} New value: ${value === null ? "none" : value}.`,
                  confirm: "Save",
                  run: (reason) => api.setPolicyValue(item.key, value, reason),
                })
              }
            />
          ))}
        </ul>
      )}
      {dialog}
    </Panel>
  );
}

function ValueRow({ item, onSave }: { item: PolicyValue; onSave: (value: number | string | null) => void }) {
  const [draft, setDraft] = useState(item.value === null ? "" : String(item.value));
  const changed = draft !== (item.value === null ? "" : String(item.value));
  return (
    <li className="py-4 first:pt-0 last:pb-0">
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          onSave(draft === "" ? null : item.kind === "number" ? Number(draft) : draft);
        }}
      >
        <Field
          id={`value-${item.key}`}
          label={item.description}
          hint={item.updated_at ? `${item.key} · changed ${formatDateTime(item.updated_at)}` : item.key}
          className="min-w-0 flex-1"
        >
          <Input
            id={`value-${item.key}`}
            type={item.kind === "date" ? "date" : "number"}
            step={item.kind === "number" ? "0.01" : undefined}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            className="max-w-56"
            aria-describedby={`value-${item.key}-hint`}
          />
        </Field>
        {changed && (
          <Button type="submit" size="sm" variant="secondary">
            Save
          </Button>
        )}
      </form>
    </li>
  );
}
