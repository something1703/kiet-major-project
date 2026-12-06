"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { ChevronLeft, Search, X } from "lucide-react";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { BankEntryDetail, BankInput, FacultyChoice, SimilarTitle } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { CATEGORIES, OUTCOME_GROUPS, OUTSIDE_SOURCES, SDGS, SOURCES } from "@/lib/bank";
import { useQuery } from "@/lib/use-query";
import { bankBase, type BankArea } from "./BankList";
import { SimilarTitles } from "./SimilarTitles";

type Values = {
  title: string;
  programme: "major" | "mini";
  source: string;
  category: string;
  department_id: string;
  problem_statement: string;
  domain: string;
  skills: string;
  expected_outcomes: string[];
  sdgs: number[];
  sdg_not_applicable: boolean;
  expert_faculty: { id: string; name: string }[];
  mentor_name: string;
  mentor_organisation: string;
  mentor_email: string;
  mentor_phone: string;
  interdisciplinary: boolean;
  participating_departments: number[];
  external_source: string;
  max_teams: string;
  committee_id: string;
};

function initial(entry: BankEntryDetail | null, area: BankArea): Values {
  return {
    title: entry?.title ?? "",
    programme: entry?.programme ?? "major",
    source: entry?.source ?? (area === "student" ? "student" : "faculty"),
    category: entry?.category ?? "",
    department_id: entry ? String(entry.department_id) : "",
    problem_statement: entry?.problem_statement ?? "",
    domain: entry?.domain ?? "",
    skills: entry?.required_skills.join(", ") ?? "",
    expected_outcomes: entry?.expected_outcomes ?? [],
    sdgs: entry?.sdgs ?? [],
    sdg_not_applicable: entry?.sdg_not_applicable ?? false,
    expert_faculty: entry?.expert_faculty ?? [],
    mentor_name: entry?.industry_mentor?.name ?? "",
    mentor_organisation: entry?.industry_mentor?.organisation ?? "",
    mentor_email: entry?.industry_mentor?.email ?? "",
    mentor_phone: entry?.industry_mentor?.phone ?? "",
    interdisciplinary: entry?.interdisciplinary ?? false,
    participating_departments: entry?.participating_departments ?? [],
    external_source: entry?.external_source ?? "",
    max_teams: String(entry?.max_teams ?? 1),
    committee_id: entry?.committee_id ?? "",
  };
}

/** What the API takes, from the form's values. */
function payload(values: Values, area: BankArea): BankInput {
  const mentor = values.mentor_name.trim()
    ? {
        name: values.mentor_name.trim(),
        organisation: values.mentor_organisation.trim(),
        email: values.mentor_email.trim() || null,
        phone: values.mentor_phone.trim() || null,
      }
    : null;
  return {
    title: values.title.trim(),
    programme: values.programme,
    source: values.source,
    category: values.category,
    problem_statement: values.problem_statement.trim(),
    domain: values.domain.trim(),
    required_skills: values.skills.split(",").map((skill) => skill.trim()).filter(Boolean),
    expected_outcomes: values.expected_outcomes,
    sdgs: values.sdg_not_applicable ? [] : values.sdgs,
    sdg_not_applicable: values.sdg_not_applicable,
    expert_faculty: values.expert_faculty.map((person) => person.id),
    industry_mentor: mentor,
    external_source: OUTSIDE_SOURCES.includes(values.source) ? values.external_source.trim() || null : null,
    committee_id: values.programme === "mini" ? values.committee_id || null : null,
    ...(area === "staff"
      ? {
          interdisciplinary: values.interdisciplinary,
          participating_departments: values.interdisciplinary ? values.participating_departments : [],
          max_teams: Number(values.max_teams) || 1,
        }
      : {}),
  };
}

/** Only what changed, so the activity log shows exactly that. */
function changes(before: BankInput, after: BankInput): BankInput {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(after)) {
    if (JSON.stringify(value) !== JSON.stringify((before as Record<string, unknown>)[key])) out[key] = value;
  }
  return out as BankInput;
}

/** Create or edit a Project Bank entry (Phase 2 step 2): the policy's fields in sections. Drafts may be incomplete. */
export function BankForm({ area, id }: { area: BankArea; id: string | null }) {
  const entry = useQuery(id ? `bank-${id}` : null, () => api.bankEntry(id ?? ""));
  if (id && entry.error) return <Notice tone="error">{entry.error}</Notice>;
  if (id && !entry.data) return <Loading />;
  const data = entry.data ?? null;
  if (data && !data.can_edit) {
    return (
      <Notice tone="warning" title="You can't change this entry now" action={<ButtonLink href={`${bankBase(area)}entry/?id=${data.id}`} size="sm">Back to the entry</ButtonLink>}>
        {data.status === "rejected" || data.status === "retired"
          ? "Rejected and retired entries are kept as they are. Propose a new entry instead."
          : "It is with the reviewers. You can change it if they return it to you."}
      </Notice>
    );
  }
  return <Form area={area} entry={data} />;
}

function Form({ area, entry }: { area: BankArea; entry: BankEntryDetail | null }) {
  const me = useMe();
  const router = useRouter();
  const base = bankBase(area);
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
  const [values, setValues] = useState<Values>(() => initial(entry, area));
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [asking, setAsking] = useState(false);
  const departments = useQuery(area === "staff" ? "departments" : null, api.departments);
  const set = (next: Partial<Values>) => setValues((current) => ({ ...current, ...next }));
  const needsReason = entry !== null && !(entry.proposed_by_id === me.person.id && (entry.status === "draft" || entry.status === "returned"));

  async function save(reason?: string) {
    setPending(true);
    setError(null);
    try {
      const body = payload(values, area);
      let saved: BankEntryDetail;
      if (entry) {
        const changed = changes(payload(initial(entry, area), area), body);
        if (Object.keys(changed).length === 0) {
          router.push(`${base}entry/?id=${entry.id}`);
          return;
        }
        saved = await api.editBankEntry(entry.id, { ...changed, ...(reason ? { reason } : {}) });
      } else {
        saved = await api.createBankEntry({ ...body, ...(superAdmin && values.department_id ? { department_id: Number(values.department_id) } : {}) });
      }
      router.push(`${base}entry/?id=${saved.id}`);
    } catch (failure) {
      setError(errorMessage(failure));
      throw failure;
    } finally {
      setPending(false);
    }
  }

  const outside = OUTSIDE_SOURCES.includes(values.source);
  return (
    <>
      <Link href={entry ? `${base}entry/?id=${entry.id}` : base} className="mb-4 inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:underline">
        <ChevronLeft aria-hidden="true" className="size-4" /> {entry ? entry.code : area === "student" ? "Project ideas" : "Project Bank"}
      </Link>
      <PageHeader
        eyebrow="Project Bank"
        title={entry ? "Edit entry" : area === "student" ? "Propose a topic" : "New entry"}
        description="Save a draft at any time. Everything marked required is checked when you send it for review."
      />
      <form
        className="space-y-6"
        onSubmit={(event) => {
          event.preventDefault();
          if (needsReason) setAsking(true);
          else void save().catch(() => undefined);
        }}
      >
        <Section title="The idea" description="A clear title is checked against every earlier project, so repeats are caught early.">
          <div className="grid gap-5 md:grid-cols-2">
            <Field id="title" label="Title" className="md:col-span-2">
              <Input id="title" required minLength={5} maxLength={300} value={values.title} onChange={(event) => set({ title: event.target.value })} />
            </Field>
            <SimilarAsYouType title={values.title} exclude={entry?.id} />
            <Field id="programme" label="Programme">
              <Select id="programme" value={values.programme} onChange={(event) => set({ programme: event.target.value as Values["programme"] })}>
                <option value="major">Major Project</option>
                <option value="mini">Mini Project</option>
              </Select>
            </Field>
            {values.programme === "mini" && <CommitteeField area={area} value={values.committee_id} onChange={(committee_id) => set({ committee_id })} />}
            {area === "staff" && (
              <Field id="source" label="Where the idea comes from">
                <Select id="source" value={values.source} onChange={(event) => set({ source: event.target.value })}>
                  {Object.entries(SOURCES).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            <Field id="category" label="Category">
              <Select id="category" required value={values.category} onChange={(event) => set({ category: event.target.value })}>
                <option value="" disabled>
                  Choose a category
                </option>
                {Object.entries(CATEGORIES).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </Select>
            </Field>
            <Field id="domain" label="Domain" hint="For example IoT, machine learning, power systems.">
              <Input id="domain" maxLength={200} value={values.domain} onChange={(event) => set({ domain: event.target.value })} aria-describedby="domain-hint" />
            </Field>
            {superAdmin && !entry && (
              <Field id="department" label="Department" hint="Leave as your own unless you are adding it for another department.">
                <Select id="department" value={values.department_id} onChange={(event) => set({ department_id: event.target.value })} aria-describedby="department-hint">
                  <option value="">Your department</option>
                  {departments.data?.map((department) => (
                    <option key={department.id} value={department.id}>
                      {department.code} · {department.name}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            {outside && (
              <Field id="external" label="Who suggested it" hint="The organisation or person outside KIET, e.g. the TBI start-up or the CRPC partner." className="md:col-span-2">
                <Input id="external" maxLength={300} value={values.external_source} onChange={(event) => set({ external_source: event.target.value })} aria-describedby="external-hint" />
              </Field>
            )}
          </div>
        </Section>

        <Section title="The problem" description="What the team will solve, the skills it needs and what it should produce.">
          <div className="space-y-5">
            <Field id="problem" label="Problem statement">
              <Textarea id="problem" className="min-h-40" maxLength={20000} value={values.problem_statement} onChange={(event) => set({ problem_statement: event.target.value })} />
            </Field>
            <Field id="skills" label="Skills needed" optional hint="Separate them with commas.">
              <Input id="skills" value={values.skills} onChange={(event) => set({ skills: event.target.value })} aria-describedby="skills-hint" />
            </Field>
            <fieldset>
              <legend className="mb-2 text-sm font-semibold text-navy-900">Expected outcomes</legend>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {OUTCOME_GROUPS.map((group) => (
                  <div key={group.title}>
                    <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-muted">{group.title}</p>
                    {Object.entries(group.items).map(([key, label]) => (
                      <Check
                        key={key}
                        label={label}
                        checked={values.expected_outcomes.includes(key)}
                        onChange={(on) => set({ expected_outcomes: on ? [...values.expected_outcomes, key] : values.expected_outcomes.filter((item) => item !== key) })}
                      />
                    ))}
                  </div>
                ))}
              </div>
            </fieldset>
          </div>
        </Section>

        <Section title="Sustainable Development Goals" description="Choose the goals the project serves, or mark it Not applicable.">
          <Check label="Not applicable" checked={values.sdg_not_applicable} onChange={(on) => set({ sdg_not_applicable: on, sdgs: on ? [] : values.sdgs })} />
          <fieldset disabled={values.sdg_not_applicable} className="mt-3 grid gap-x-4 gap-y-1 disabled:opacity-50 sm:grid-cols-2 lg:grid-cols-3">
            <legend className="sr-only">Goals</legend>
            {SDGS.map((name, index) => (
              <Check
                key={name}
                label={`${index + 1}. ${name}`}
                checked={values.sdgs.includes(index + 1)}
                onChange={(on) => set({ sdgs: on ? [...values.sdgs, index + 1].sort((a, b) => a - b) : values.sdgs.filter((goal) => goal !== index + 1) })}
              />
            ))}
          </fieldset>
        </Section>

        <Section title="People" description="Faculty who know the domain, and an industry mentor if there is one. Industry mentors do not sign in.">
          <div className="space-y-5">
            <FacultyPicker chosen={values.expert_faculty} onChange={(expert_faculty) => set({ expert_faculty })} />
            <div className="grid gap-5 md:grid-cols-2">
              <Field id="mentor-name" label="Industry mentor" optional>
                <Input id="mentor-name" maxLength={120} value={values.mentor_name} onChange={(event) => set({ mentor_name: event.target.value })} />
              </Field>
              <Field id="mentor-organisation" label="Organisation" optional>
                <Input id="mentor-organisation" maxLength={160} value={values.mentor_organisation} onChange={(event) => set({ mentor_organisation: event.target.value })} />
              </Field>
              <Field id="mentor-email" label="Mentor's email" optional>
                <Input id="mentor-email" type="email" value={values.mentor_email} onChange={(event) => set({ mentor_email: event.target.value })} />
              </Field>
              <Field id="mentor-phone" label="Mentor's phone" optional>
                <Input id="mentor-phone" type="tel" maxLength={20} value={values.mentor_phone} onChange={(event) => set({ mentor_phone: event.target.value })} />
              </Field>
            </div>
          </div>
        </Section>

        {area === "staff" && (
          <Section title="Teams and departments" description="How many teams may take it, and whether other departments take part.">
            <div className="space-y-5">
              <Field id="max-teams" label="Teams that may take it" className="max-w-48">
                <Input id="max-teams" type="number" min={1} max={50} value={values.max_teams} onChange={(event) => set({ max_teams: event.target.value })} />
              </Field>
              <Check label="Interdisciplinary: other departments take part" checked={values.interdisciplinary} onChange={(on) => set({ interdisciplinary: on })} />
              {values.interdisciplinary && (
                <fieldset className="grid gap-x-4 gap-y-1 sm:grid-cols-2 lg:grid-cols-3">
                  <legend className="mb-2 text-sm font-semibold text-navy-900">Participating departments</legend>
                  {departments.data
                    ?.filter((department) => department.active && !isHome(department, values.department_id || String(entry?.department_id ?? ""), me.person.department))
                    .map((department) => (
                      <Check
                        key={department.id}
                        label={`${department.code} · ${department.name}`}
                        checked={values.participating_departments.includes(department.id)}
                        onChange={(on) =>
                          set({
                            participating_departments: on
                              ? [...values.participating_departments, department.id]
                              : values.participating_departments.filter((item) => item !== department.id),
                          })
                        }
                      />
                    ))}
                </fieldset>
              )}
            </div>
          </Section>
        )}

        <div className="sticky bottom-0 -mx-4 flex flex-wrap items-center gap-3 border-t border-line bg-surface/95 px-4 py-4 backdrop-blur sm:mx-0 sm:rounded-3xl sm:border sm:px-6">
          {error && (
            <div className="w-full">
              <Notice tone="error">{error}</Notice>
            </div>
          )}
          <Button type="submit" pending={pending}>
            {entry ? "Save changes" : "Save draft"}
          </Button>
          <ButtonLink href={entry ? `${base}entry/?id=${entry.id}` : base} variant="ghost">
            Cancel
          </ButtonLink>
          {!entry && <p className="text-sm text-muted">Only you see a draft until you send it for review.</p>}
        </div>
      </form>

      <ReasonDialog
        open={asking}
        title="Why are you changing it?"
        explanation="This entry is someone else's or is already being reviewed, so the change is explained in the activity log."
        confirmLabel="Save changes"
        onClose={() => setAsking(false)}
        onConfirm={(reason) => save(reason)}
      />
    </>
  );
}

/** The entry's own department: chosen, the entry's, or (for a new entry) the proposer's. */
function isHome(department: { id: number; code: string; name: string }, chosenId: string, ownLabel: string | null) {
  if (chosenId) return String(department.id) === chosenId;
  return ownLabel !== null && (department.code === ownLabel || department.name === ownLabel);
}

/** Mini Projects run through domain steering committees: a pool problem or a student topic goes to one. */
function CommitteeField({ area, value, onChange }: { area: BankArea; value: string; onChange: (value: string) => void }) {
  const committees = useQuery("committees-mini", () => api.committees({ programme: "mini" }));
  const steering = (committees.data ?? []).filter((committee) => committee.kind === "steering");
  return (
    <Field id="committee" label="Steering committee" hint={area === "student" ? "The committee for your topic's domain. It recommends it to the Dean." : "Whose pool this problem is in."}>
      <Select id="committee" value={value} onChange={(event) => onChange(event.target.value)} aria-describedby="committee-hint">
        <option value="">Choose a committee</option>
        {steering.map((committee) => (
          <option key={committee.id} value={committee.id}>
            {committee.department} · {committee.name}
            {committee.domain ? ` (${committee.domain})` : ""}
          </option>
        ))}
      </Select>
    </Field>
  );
}

function Section({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  const id = `section-${title.toLowerCase().replace(/[^a-z]+/g, "-")}`;
  return (
    <Panel title={title} description={description} id={id}>
      {children}
    </Panel>
  );
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm text-ink">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} className="size-5 shrink-0 accent-brand-600" />
      {label}
    </label>
  );
}

/** Earlier titles like the one being typed, checked after a pause (§15.2). Informative here; submitting enforces it. */
function SimilarAsYouType({ title, exclude }: { title: string; exclude?: string }) {
  const [matches, setMatches] = useState<SimilarTitle[]>([]);
  const trimmed = title.trim();
  useEffect(() => {
    if (trimmed.length < 10) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      api.similarTitles(trimmed, exclude).then(
        (found) => !cancelled && setMatches(found),
        () => undefined,
      );
    }, 600);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [trimmed, exclude]);
  if (trimmed.length < 10 || matches.length === 0) return null;
  return (
    <div className="space-y-3 rounded-2xl bg-amber-50 p-4 ring-1 ring-amber-100 md:col-span-2" role="status">
      <p className="text-sm font-semibold text-amber-900">
        This title looks like {matches.length === 1 ? "an earlier project" : `${matches.length} earlier projects`}. KIET does not repeat projects without an academic
        justification, which you give when you send it for review.
      </p>
      <SimilarTitles matches={matches} limit={3} />
    </div>
  );
}

/** Search active faculty by name or employee number and add them as domain experts. */
function FacultyPicker({ chosen, onChange }: { chosen: { id: string; name: string }[]; onChange: (chosen: { id: string; name: string }[]) => void }) {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const results = useQuery(search.length >= 2 ? `faculty-${search}` : null, () => api.facultyChoices(search));
  const options = (results.data ?? []).filter((person: FacultyChoice) => !chosen.some((item) => item.id === person.id));
  return (
    <div>
      <Field id="faculty-search" label="Expert faculty" optional hint="Type a name or employee number, then choose.">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <Input
              id="faculty-search"
              type="search"
              value={typed}
              aria-describedby="faculty-search-hint"
              onChange={(event) => setTyped(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  setSearch(typed.trim());
                }
              }}
              className="pl-10"
            />
          </div>
          <Button variant="dark" onClick={() => setSearch(typed.trim())} disabled={typed.trim().length < 2}>
            Find
          </Button>
        </div>
      </Field>
      {search.length >= 2 && results.data && (
        <ul className="mt-2 divide-y divide-line rounded-2xl bg-white ring-1 ring-line" aria-label="Faculty found">
          {options.length === 0 ? (
            <li className="px-4 py-3 text-sm text-muted">No one else matches “{search}”.</li>
          ) : (
            options.map((person) => (
              <li key={person.id}>
                <button
                  type="button"
                  className="flex min-h-11 w-full items-center justify-between px-4 py-2 text-left text-sm hover:bg-surface"
                  onClick={() => onChange([...chosen, { id: person.id, name: person.name }])}
                >
                  <span className="font-semibold text-ink">{person.name}</span>
                  <span className="text-muted">{person.department ?? ""} · Add</span>
                </button>
              </li>
            ))
          )}
        </ul>
      )}
      {chosen.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-2" aria-label="Expert faculty chosen">
          {chosen.map((person) => (
            <li key={person.id} className="inline-flex items-center gap-1 rounded-full bg-navy-900 py-1 pl-3 pr-1 text-sm font-semibold text-white">
              {person.name}
              <button
                type="button"
                aria-label={`Remove ${person.name}`}
                onClick={() => onChange(chosen.filter((item) => item.id !== person.id))}
                className="flex size-7 items-center justify-center rounded-full hover:bg-white/15"
              >
                <X aria-hidden="true" className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
