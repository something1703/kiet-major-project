"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ChevronDown, ChevronLeft, Crown, Pencil, Plus, Search, UserMinus } from "lucide-react";
import { ContactCard } from "@/components/ContactCard";
import { ChangeRequests } from "./ChangeRequests";
import { PreferencesPanel } from "./PreferencesPanel";
import { NotesTab, ProgressTab, RejectionsPanel, SubmissionsTab, SynopsisCallout } from "./MonitoringTabs";
import { ProposalTab } from "./ProposalTab";
import { MarkingLinks, OutcomesPanel } from "./AssessmentPanels";
import { MarksTab } from "./MarksTab";
import { EditStudent } from "./EditStudent";
import { MyAbsenceBanner, TeamAbsenceNotice } from "@/components/AbsenceAlerts";
import { RejectionBanner } from "@/components/RejectionBanner";
import { useReason } from "@/components/useReason";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { InterdisciplinaryType, RoleName, TeamDetail } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES, SDGS } from "@/lib/bank";
import { formatDateTime, groupName, groupNumber } from "@/lib/format";
import { INTERDISCIPLINARY, MENTOR_KIND, TEAM_STATUS } from "@/lib/teams";
import { useQuery } from "@/lib/use-query";

/** Who gets the Marks tab: the people who run the department's projects (the server checks marks.view_unpublished too). */
const MARKS_READERS: RoleName[] = ["super_admin", "dean", "dept_admin", "project_coordinator"];

/** A team page (ui-ux §5.2): students and staff share the layout; staff with rights get the actions. */
export function TeamView({ area, id }: { area: "staff" | "student"; id: string | null }) {
  const team = useQuery(id ? `team-${id}` : null, () => api.team(id ?? ""));
  const back = area === "staff" ? "/staff/teams/" : "/";
  if (!id) return <Notice tone="error">No team was chosen.</Notice>;
  if (team.error)
    return (
      <Notice tone="error" action={<ButtonLink href={back} size="sm">Back</ButtonLink>}>
        {team.error}
      </Notice>
    );
  if (!team.data) return <Loading />;
  return <Team area={area} team={team.data} onChange={team.setData} reload={team.reload} />;
}

function Team({ area, team, onChange, reload }: { area: "staff" | "student"; team: TeamDetail; onChange: (team: TeamDetail) => void; reload: () => void }) {
  const [done, setDone] = useState<string | null>(null);
  const { ask, dialog } = useReason(reload);
  const changed = (next: TeamDetail, message: string) => {
    onChange(next);
    setDone(message);
  };
  const status = TEAM_STATUS[team.status];
  const me = useMe();
  // The Marks tab is for the people who run projects and, since 12 Dec 2026, the team's own guide (the panel's marks and
  // remarks for their students); nobody has a Timeline tab now (rejections show on the Overview).
  const guidesIt = team.mentor_details.some((mentor) => mentor.person_id === me.person.id);
  const marksReader = area === "staff" && (guidesIt || me.person.roles.some((role) => MARKS_READERS.includes(role.role)));
  const tabs = TABS.filter((item) => item.key !== "marks" || marksReader);
  const [tab, setTab] = useTab(tabs);
  const supervisor = team.mentor_details.find((mentor) => mentor.kind === "supervisor");
  // The member whose details the guide (or a super admin) is editing.
  const [editingStudent, setEditingStudent] = useState<string | null>(null);
  const editingMember = team.member_details.find((member) => member.person_id === editingStudent);
  return (
    <>
      {area === "staff" && (
        <Link href="/staff/teams/" className="mb-4 inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:underline">
          <ChevronLeft aria-hidden="true" className="size-4" /> Teams
        </Link>
      )}
      <PageHeader
        eyebrow={[groupNumber(team.code) !== null ? groupName(team.code) : null, team.code, PROGRAMMES[team.programme]].filter(Boolean).join(" · ")}
        title={team.title || "No project yet"}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Pill tone={status.tone}>{status.label}</Pill>
            {team.interdisciplinary_type && <Pill tone={team.interdisciplinary_confirmed ? "green" : "orange"}>{team.interdisciplinary_confirmed ? "Interdisciplinary" : "Interdisciplinary (to confirm)"}</Pill>}
            {team.bank_entry?.sdgs.map((goal) => (
              <Pill key={goal}>SDG {goal}</Pill>
            ))}
            <span className="text-sm text-muted">
              {team.department} · {team.run}
            </span>
          </span>
        }
        actions={
          area === "staff" &&
          team.can_allocate &&
          // A team that already has its title (given by the department) needs no Project Bank allocation.
          (team.bank_entry || !team.title) &&
          (team.status === "forming" || team.status === "active") && (
            <ButtonLink href={`/staff/allocation/?team=${team.id}`} variant={team.bank_entry ? "secondary" : "primary"}>
              {team.bank_entry ? "Change project" : "Allocate a project"}
            </ButtonLink>
          )
        }
      />
      {area === "student" && <RejectionBanner teamId={team.id} />}
      {area === "student" && <MyAbsenceBanner teamId={team.id} />}
      {area === "staff" && <TeamAbsenceNotice teamId={team.id} />}
      <TeamTabs tabs={tabs} tab={tab} onTab={setTab} />
      {area === "student" && (tab === "overview" || tab === "proposal") && (
        <div className="mb-6">
          <SynopsisCallout team={team} />
        </div>
      )}
      {tab === "marks" && <MarksTab team={team} />}
      {tab === "proposal" && <ProposalTab team={team} />}
      {tab === "progress" && <ProgressTab team={team} area={area} />}
      {tab === "submissions" && <SubmissionsTab team={team} />}
      {tab === "notes" && <NotesTab team={team} />}
      {tab === "overview" && (
      <div className="space-y-6">
        <div aria-live="polite">{done && <Notice tone="success">{done}</Notice>}</div>
        {area === "student" && <RejectionsPanel team={team} />}
        {!team.bank_entry && !team.title && team.status === "forming" && (
          <Notice title="No project allocated yet">
            {area === "student" ? "Your department allocates a project from its Project Bank. You'll see it here." : "Allocate an approved Project Bank idea when the team is complete."}
          </Notice>
        )}
        {!team.bank_entry && team.title && <ProjectTitle team={team} canEdit={area === "staff" && team.can_edit} canEditTitle={area === "staff" && Boolean(team.can_edit_title)} onDone={changed} />}
        {team.bank_entry && (
          <Panel title="Project" id="project">
            <p className="font-semibold text-ink">{team.bank_entry.title}</p>
            <p className="mt-1 text-sm text-muted">
              {team.bank_entry.code} · {team.bank_entry.domain}
              {team.bank_entry.sdgs.length > 0 && ` · ${team.bank_entry.sdgs.map((goal) => SDGS[goal - 1]).join(", ")}`}
            </p>
            <Link href={`${area === "staff" ? "/staff/bank" : "/bank"}/entry/?id=${team.bank_entry.id}`} className="mt-2 inline-block text-sm font-semibold text-brand-600 hover:underline">
              Read the full idea
            </Link>
          </Panel>
        )}

        <section aria-labelledby="members-heading">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="members-heading" className="font-display text-lg font-bold text-navy-900">
              Members
            </h2>
            <span className="text-xs text-muted">
              {team.member_details.length} of {team.team_min}–{team.team_max}
              {team.size_exception_reason && ` · larger team: ${team.size_exception_reason}`}
            </span>
          </div>
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {team.member_details.map((member) => (
              <li key={member.person_id}>
                <ContactCard
                  name={member.name}
                  label={member.role === "leader" ? "Team leader" : "Member"}
                  detail={[member.roll_no, member.department, member.section].filter(Boolean).join(" · ")}
                  email={member.email}
                  phone={member.phone}
                  actions={
                    (team.can_edit || team.can_edit_students) && (
                      <>
                        {team.can_edit_students && (
                          <Button size="sm" variant="ghost" onClick={() => setEditingStudent(member.person_id)}>
                            <Pencil aria-hidden="true" className="size-4" /> Edit details
                          </Button>
                        )}
                        {team.can_edit && member.role !== "leader" && member.department === team.department && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              ask({
                                title: `Make ${member.name} the leader?`,
                                explanation: `The leader is the team's first contact. The team belongs to its leader's department, ${team.department}.`,
                                confirm: "Make leader",
                                run: async (reason) => changed(await api.setLeader(team.id, member.person_id, reason), `${member.name} now leads the team.`),
                              })
                            }
                          >
                            <Crown aria-hidden="true" className="size-4" /> Make leader
                          </Button>
                        )}
                        {team.can_edit && team.member_details.length > 1 && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              ask({
                                title: `Remove ${member.name} from ${team.code}?`,
                                explanation: "They stay in the team's history. A change students ask for goes through a change request instead.",
                                confirm: "Remove",
                                tone: "danger",
                                run: async (reason) => changed(await api.removeMember(team.id, member.person_id, reason), `${member.name} removed.`),
                              })
                            }
                          >
                            <UserMinus aria-hidden="true" className="size-4" /> Remove
                          </Button>
                        )}
                      </>
                    )
                  }
                />
              </li>
            ))}
          </ul>
          {editingMember && (
            <div className="mt-4">
              <EditStudent
                key={editingMember.person_id}
                member={editingMember}
                superAdmin={me.person.roles.some((role) => role.role === "super_admin")}
                onCancel={() => setEditingStudent(null)}
                onSaved={async (message) => {
                  setEditingStudent(null);
                  changed(await api.team(team.id), message);
                }}
              />
            </div>
          )}
          {team.can_edit && <AddMember team={team} onDone={changed} />}
          {!team.contacts_shown && area === "staff" && <p className="mt-2 text-xs text-muted">Contact details are shown to the team, its mentors and the staff who run it.</p>}
        </section>

        <section aria-labelledby="mentors-heading">
          <h2 id="mentors-heading" className="mb-3 font-display text-lg font-bold text-navy-900">
            {team.programme === "mini" ? "Committee and mentors" : "Mentors"}
          </h2>
          {team.committee && (
            <p className="mb-3 text-sm text-ink">
              Guided by the <span className="font-semibold">{team.committee}</span>.
            </p>
          )}
          {team.mentor_details.length === 0 && !team.committee && (
            <p className="mb-3 text-sm text-muted">{team.programme === "major" ? "No supervisor yet." : "No committee yet."}</p>
          )}
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {team.mentor_details.map((mentor) => (
              <li key={mentor.id}>
                <ContactCard
                  name={mentor.name}
                  label={MENTOR_KIND[mentor.kind]}
                  detail={[mentor.department, mentor.contribution].filter(Boolean).join(" · ")}
                  email={mentor.email}
                  phone={mentor.phone}
                  actions={
                    team.can_assign_mentor && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          ask({
                            title: `End ${mentor.name}'s mentoring?`,
                            explanation: "They stop seeing this team. The history keeps who mentored it and when.",
                            confirm: "End",
                            tone: "danger",
                            run: async (reason) => changed(await api.endMentor(team.id, mentor.id, reason), `${mentor.name} no longer mentors the team.`),
                          })
                        }
                      >
                        End
                      </Button>
                    )
                  }
                />
              </li>
            ))}
          </ul>
          {team.can_assign_mentor && <AssignMentor team={team} hasSupervisor={Boolean(supervisor)} onDone={changed} />}
        </section>

        {area === "staff" && <MarkingLinks team={team} />}
        <OutcomesPanel team={team} />
        {!team.bank_entry && !team.title && <PreferencesPanel team={team} />}
        <ChangeRequests team={team} onApplied={reload} />
        {/* A claim waiting for this reader's confirmation stays in sight; otherwise it lives under "More". */}
        {(area === "student" || (team.interdisciplinary_type && !team.interdisciplinary_confirmed && team.can_confirm_interdisciplinary)) && (
          <Interdisciplinary team={team} onDone={changed} />
        )}
        {area === "staff" && (
          <More team={team}>
            {!(team.interdisciplinary_type && !team.interdisciplinary_confirmed && team.can_confirm_interdisciplinary) && <Interdisciplinary team={team} onDone={changed} />}
            {team.can_edit && <TeamStatus team={team} onDone={changed} />}
            <EarlierMembers team={team} />
          </More>
        )}
        {area === "student" && <EarlierMembers team={team} />}
      </div>
      )}
      {dialog}
    </>
  );
}

/** Less-used details and actions, folded away so the page reads simply. Hidden when there is nothing in it. */
function More({ team, children }: { team: TeamDetail; children: React.ReactNode }) {
  const anything = team.can_edit || Boolean(team.interdisciplinary_type) || team.past_members.length > 0;
  if (!anything) return null;
  return (
    <details className="group rounded-3xl bg-white ring-1 ring-line">
      <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-5 font-semibold text-navy-900">
        <span>
          More <span className="font-normal text-muted">· interdisciplinary, withdraw the team, earlier members</span>
        </span>
        <ChevronDown aria-hidden="true" className="size-4 transition-transform group-open:rotate-180" />
      </summary>
      <div className="space-y-4 px-5 pb-5">{children}</div>
    </details>
  );
}

function EarlierMembers({ team }: { team: TeamDetail }) {
  if (team.past_members.length === 0) return null;
  return (
          <Panel title="Earlier members" id="past">
            <ul className="space-y-2 text-sm">
              {team.past_members.map((member) => (
                <li key={`${member.person_id}-${member.left_at}`}>
                  <span className="font-semibold text-ink">{member.name}</span>
                  <span className="text-muted">
                    {" "}
                    · left {member.left_at && formatDateTime(member.left_at)}
                    {member.left_reason && `: ${member.left_reason}`}
                  </span>
                </li>
              ))}
            </ul>
          </Panel>
  );
}

/** Add a student (12 Dec 2026): one without a team, one moved from another team (logged on both, with the same reason),
 *  or, for a super admin or the department admin, a student missing from the imported sheets, added here by hand. */
function AddMember({ team, onDone }: { team: TeamDetail; onDone: (team: TeamDetail, message: string) => void }) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [chosen, setChosen] = useState<{ id: string; name: string; from: string | null } | null>(null);
  const [adding, setAdding] = useState(false);
  const [reason, setReason] = useState("");
  const [sizeReason, setSizeReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const found = useQuery(search.length >= 2 ? `eligible-all-${team.run_id}-${search}` : null, () => api.eligibleStudents(team.run_id, search, true));
  const needsSize = team.programme === "mini" && team.team_preferred !== null && team.member_details.length + 1 > team.team_preferred && !team.size_exception_reason;
  if (team.member_details.length >= team.team_max)
    return (
      <p className="mt-3 text-sm text-muted">
        This team has the most students a team may have ({team.team_max}). To add someone, remove a student first.
      </p>
    );
  if (!open)
    return (
      <Button variant="secondary" size="sm" className="mt-3" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" className="size-4" /> Add a student
      </Button>
    );

  const mine = new Set(team.member_details.map((member) => member.person_id));
  const results = (found.data ?? []).filter((student) => !mine.has(student.id));

  async function add(event: React.FormEvent) {
    event.preventDefault();
    if (!chosen) return;
    setPending(true);
    setError(null);
    try {
      const changed = await api.addMember(team.id, chosen.id, reason.trim(), needsSize ? sizeReason.trim() : undefined, chosen.from !== null);
      onDone(changed, chosen.from ? `${chosen.name} moved here from ${chosen.from}.` : `${chosen.name} added.`);
      setOpen(false);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={add} className="mt-3 space-y-4 rounded-2xl bg-surface p-4">
      <div className="flex items-end gap-2">
        <Field id="add-search" label="Find a student" className="flex-1">
          <div className="relative">
            <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <Input
              id="add-search"
              type="search"
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  setSearch(typed.trim());
                }
              }}
              className="pl-10"
              placeholder="Name or roll number"
            />
          </div>
        </Field>
        <Button variant="dark" onClick={() => setSearch(typed.trim())} disabled={typed.trim().length < 2}>
          Find
        </Button>
      </div>
      {found.data && (
        <ul className="divide-y divide-line rounded-2xl bg-white ring-1 ring-line">
          {results.length === 0 && <li className="px-4 py-3 text-sm text-muted">No student of this batch matches.</li>}
          {results.map((student) => (
            <li key={student.id}>
              <label className="flex min-h-11 cursor-pointer flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2 text-sm">
                <input
                  type="radio"
                  name="student"
                  className="size-4 accent-brand-600"
                  checked={chosen?.id === student.id}
                  onChange={() => setChosen({ id: student.id, name: student.name, from: student.team_code ?? null })}
                />
                <span className="font-semibold text-ink">{student.name}</span>
                <span className="text-muted">{[student.roll_no, student.department, student.section && `Section ${student.section}`].filter(Boolean).join(" · ")}</span>
                {student.team_code ? <Pill tone="amber">In {student.team_code}</Pill> : <Pill tone="green">No team</Pill>}
              </label>
            </li>
          ))}
        </ul>
      )}
      {chosen?.from && (
        <Notice tone="warning">
          {chosen.name} is in {chosen.from}. Adding them here moves them out of {chosen.from}; the reason below is logged on both teams.
        </Notice>
      )}
      {team.can_add_student &&
        (adding ? (
          <NewStudent
            team={team}
            onCancel={() => setAdding(false)}
            onMade={(student) => {
              setChosen({ id: student.id, name: student.name, from: null });
              setTyped(student.name);
              setSearch(student.name);
              setAdding(false);
            }}
          />
        ) : (
          <p className="text-sm text-muted">
            Not in the portal yet?{" "}
            <button type="button" className="font-semibold text-brand-700 underline underline-offset-2" onClick={() => setAdding(true)}>
              Add a new student
            </button>
          </p>
        ))}
      {needsSize && (
        <Field id="add-size" label="Why a larger team" hint={`Mini Project teams are ${team.team_preferred} students; more only in special cases.`}>
          <Input id="add-size" required minLength={10} value={sizeReason} onChange={(event) => setSizeReason(event.target.value)} aria-describedby="add-size-hint" />
        </Field>
      )}
      <Field id="add-reason" label="Reason" hint="Kept in the activity log. At least 10 characters.">
        <Input id="add-reason" required minLength={10} value={reason} onChange={(event) => setReason(event.target.value)} aria-describedby="add-reason-hint" />
      </Field>
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex gap-3">
        <Button type="submit" pending={pending} disabled={!chosen}>
          {chosen?.from ? `Move to ${team.code}` : "Add to team"}
        </Button>
        <Button variant="ghost" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

/** A student missing from the imported sheets, added by hand (12 Dec 2026). Not a nested form: the fields sit inside AddMember's. */
function NewStudent({ team, onCancel, onMade }: { team: TeamDetail; onCancel: () => void; onMade: (student: { id: string; name: string }) => void }) {
  const [name, setName] = useState("");
  const [roll, setRoll] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [section, setSection] = useState("");
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sections = useQuery(`sections-${team.department_id}`, () => api.sections(team.department_id));
  const choices = (sections.data ?? []).filter((item) => team.admission_year == null || item.admission_year === team.admission_year);
  const ready = name.trim().length >= 2 && email.trim() && section && reason.trim().length >= 10;

  async function make() {
    setPending(true);
    setError(null);
    try {
      const made = await api.createStudent({
        name: name.trim(),
        roll_no: roll.trim(),
        email: email.trim(),
        phone: phone.trim() || null,
        section_id: section,
        reason: reason.trim(),
      });
      onMade(made);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="space-y-3 rounded-2xl bg-white p-4 ring-1 ring-line">
      <p className="text-sm font-semibold text-ink">Add a student who is not in the portal</p>
      <p className="text-sm text-muted">Search first: add a student here only when they are missing from the imported sheets.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="new-name" label="Full name">
          <Input id="new-name" value={name} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field id="new-email" label="KIET email">
          <Input id="new-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="name.2428it1000@kiet.edu" />
        </Field>
        <Field id="new-roll" label="Roll number" hint="Leave blank if you don't have it; add it later with Edit details.">
          <Input id="new-roll" value={roll} onChange={(event) => setRoll(event.target.value)} aria-describedby="new-roll-hint" />
        </Field>
        <Field id="new-phone" label="Phone (optional)">
          <Input id="new-phone" type="tel" value={phone} onChange={(event) => setPhone(event.target.value)} />
        </Field>
        <Field id="new-section" label="Section">
          <Select id="new-section" value={section} onChange={(event) => setSection(event.target.value)}>
            <option value="">Choose a section</option>
            {choices.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="new-reason" label="Why they are added by hand" hint="Kept in the activity log. At least 10 characters.">
          <Input id="new-reason" value={reason} onChange={(event) => setReason(event.target.value)} aria-describedby="new-reason-hint" />
        </Field>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex gap-3">
        <Button variant="dark" pending={pending} disabled={!ready} onClick={make}>
          Add to the portal
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

function AssignMentor({ team, hasSupervisor, onDone }: { team: TeamDetail; hasSupervisor: boolean; onDone: (team: TeamDetail, message: string) => void }) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [chosen, setChosen] = useState<{ id: string; name: string } | null>(null);
  const [kind, setKind] = useState<"supervisor" | "co_supervisor">(hasSupervisor ? "co_supervisor" : "supervisor");
  const [contribution, setContribution] = useState("");
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const found = useQuery(search.length >= 2 ? `faculty-${search}` : null, () => api.facultyChoices(search));
  const replacing = kind === "supervisor" && hasSupervisor;
  if (!open)
    return (
      <Button variant="secondary" size="sm" className="mt-3" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" className="size-4" /> {hasSupervisor ? "Add a mentor" : "Assign a supervisor"}
      </Button>
    );

  async function assign(event: React.FormEvent) {
    event.preventDefault();
    if (!chosen) return;
    setPending(true);
    setError(null);
    try {
      const next = await api.assignMentor(team.id, {
        person_id: chosen.id,
        kind,
        contribution: contribution.trim() || null,
        ...(replacing ? { reason: reason.trim() } : {}),
      });
      onDone(next, `${chosen.name} is now ${kind === "supervisor" ? "the supervisor" : "a co-supervisor"}.`);
      setOpen(false);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={assign} className="mt-3 space-y-4 rounded-2xl bg-surface p-4">
      <div className="grid gap-4 sm:grid-cols-[1fr_auto]">
        <Field id="mentor-search" label="Find a faculty member">
          <Input
            id="mentor-search"
            type="search"
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                setSearch(typed.trim());
              }
            }}
            placeholder="Name or employee number"
          />
        </Field>
        <Field id="mentor-kind" label="As">
          <Select id="mentor-kind" value={kind} onChange={(event) => setKind(event.target.value as typeof kind)}>
            <option value="supervisor">Supervisor</option>
            <option value="co_supervisor">Co-supervisor</option>
          </Select>
        </Field>
      </div>
      <Button variant="dark" size="sm" onClick={() => setSearch(typed.trim())} disabled={typed.trim().length < 2}>
        Find
      </Button>
      {found.data && (
        <ul className="divide-y divide-line rounded-2xl bg-white ring-1 ring-line">
          {found.data.length === 0 && <li className="px-4 py-3 text-sm text-muted">No faculty member matches.</li>}
          {found.data.map((person) => (
            <li key={person.id}>
              <label className="flex min-h-11 cursor-pointer items-center gap-3 px-4 py-2 text-sm">
                <input type="radio" name="mentor" className="size-4 accent-brand-600" checked={chosen?.id === person.id} onChange={() => setChosen({ id: person.id, name: person.name })} />
                <span className="font-semibold text-ink">{person.name}</span>
                <span className="text-muted">
                  {person.department}
                  {person.employee_no && ` · staff no. ${person.employee_no}`}
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
      {kind === "co_supervisor" && (
        <Field id="mentor-contribution" label="What they contribute" optional hint="For a co-supervisor from another department this is what makes the project interdisciplinary (§6.7).">
          <Textarea id="mentor-contribution" className="min-h-20" value={contribution} onChange={(event) => setContribution(event.target.value)} aria-describedby="mentor-contribution-hint" />
        </Field>
      )}
      {replacing && (
        <Field id="mentor-reason" label="Why the supervisor changes" hint="At least 10 characters, kept in the activity log.">
          <Input id="mentor-reason" required minLength={10} value={reason} onChange={(event) => setReason(event.target.value)} aria-describedby="mentor-reason-hint" />
        </Field>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex gap-3">
        <Button type="submit" pending={pending} disabled={!chosen}>
          {replacing ? "Change supervisor" : "Assign"}
        </Button>
        <Button variant="ghost" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Interdisciplinary({ team, onDone }: { team: TeamDetail; onDone: (team: TeamDetail, message: string) => void }) {
  const [claiming, setClaiming] = useState(false);
  const [type, setType] = useState<InterdisciplinaryType>(team.interdisciplinary_type ?? "cross_dept_cosupervisor");
  const [claim, setClaim] = useState("");
  const [error, setError] = useState<string | null>(null);
  const { ask, dialog } = useReason(() => undefined);
  if (!team.interdisciplinary_type && !team.can_edit) return null;
  return (
    <Panel title="Interdisciplinary" id="interdisciplinary" description="At least 30% of a department's projects should be interdisciplinary (§6.7). Only confirmed ones count.">
      {team.interdisciplinary_type ? (
        <div className="space-y-2 text-sm">
          <p className="font-semibold text-ink">{INTERDISCIPLINARY[team.interdisciplinary_type]}</p>
          {team.interdisciplinary_claim && <p className="text-muted">{team.interdisciplinary_claim}</p>}
          {team.interdisciplinary_confirmed ? (
            <p className="text-emerald-800">
              Confirmed by {team.interdisciplinary_confirmed_by}
              {team.interdisciplinary_confirmed_at && `, ${formatDateTime(team.interdisciplinary_confirmed_at)}`}: {team.interdisciplinary_remark}
            </p>
          ) : (
            team.can_confirm_interdisciplinary && (
              <Button
                size="sm"
                onClick={() =>
                  ask({
                    title: "Confirm it is interdisciplinary?",
                    explanation: "Mere adoption of a title or a faculty member taking part does not count (§6.7). Say what each department contributes.",
                    confirm: "Confirm",
                    run: async (reason) => onDone(await api.confirmInterdisciplinary(team.id, reason), "Confirmed as interdisciplinary."),
                  })
                }
              >
                Confirm
              </Button>
            )
          )}
        </div>
      ) : (
        <p className="text-sm text-muted">Not claimed.</p>
      )}
      {team.can_edit && !claiming && (
        <Button size="sm" variant="ghost" className="mt-3" onClick={() => setClaiming(true)}>
          {team.interdisciplinary_type ? "Change the claim" : "Claim interdisciplinary"}
        </Button>
      )}
      {claiming && (
        <form
          className="mt-4 space-y-3 rounded-2xl bg-surface p-4"
          onSubmit={async (event) => {
            event.preventDefault();
            setError(null);
            try {
              onDone(await api.claimInterdisciplinary(team.id, type, claim.trim()), "Claim recorded. A coordinator confirms it.");
              setClaiming(false);
            } catch (failure) {
              setError(errorMessage(failure));
            }
          }}
        >
          <Field id="claim-type" label="How">
            <Select id="claim-type" value={type} onChange={(event) => setType(event.target.value as InterdisciplinaryType)}>
              {Object.entries(INTERDISCIPLINARY).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="claim-text" label="What each department contributes" hint="At least 10 characters.">
            <Textarea id="claim-text" required minLength={10} value={claim} onChange={(event) => setClaim(event.target.value)} aria-describedby="claim-text-hint" />
          </Field>
          {error && <Notice tone="error">{error}</Notice>}
          <div className="flex gap-3">
            <Button type="submit" size="sm">
              Record claim
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setClaiming(false)}>
              Cancel
            </Button>
          </div>
        </form>
      )}
      {dialog}
    </Panel>
  );
}

/** A project given by its title (the department's list), not a Project Bank idea: staff correct the title with a reason,
 * and mark the team active once its project is settled. */
function ProjectTitle({
  team,
  canEdit,
  canEditTitle,
  onDone,
}: {
  team: TeamDetail;
  canEdit: boolean;
  canEditTitle: boolean;
  onDone: (team: TeamDetail, message: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(team.title);
  const { ask, dialog } = useReason(() => undefined);
  return (
    <Panel
      title="Project"
      id="project"
      description="The project title. Only the team's guide (or a super admin) changes it, with a reason that is kept in the activity log."
      actions={
        (canEdit || canEditTitle) &&
        !editing && (
          <div className="flex flex-wrap gap-2">
            {canEdit && team.status === "forming" && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() =>
                  ask({
                    title: `Mark ${team.code} active?`,
                    explanation: "The team and its project are settled. Nothing else changes.",
                    confirm: "Mark active",
                    run: async (reason) => onDone(await api.changeTeam(team.id, { status: "active", reason }), "The team is active."),
                  })
                }
              >
                Mark active
              </Button>
            )}
            {canEditTitle && (
              <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>
                Change title
              </Button>
            )}
          </div>
        )
      }
    >
      {editing ? (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            ask({
              title: "Change the project title?",
              explanation: `From “${team.title}” to “${title.trim()}”. The old title stays in the team's history.`,
              confirm: "Change title",
              run: async (reason) => {
                onDone(await api.changeTeam(team.id, { title: title.trim(), reason }), "Title changed.");
                setEditing(false);
              },
            });
          }}
        >
          <Field id="team-title" label="Title" className="min-w-0 flex-1">
            <Input id="team-title" value={title} onChange={(event) => setTitle(event.target.value)} minLength={5} maxLength={300} required />
          </Field>
          <Button type="submit" size="sm" disabled={title.trim().length < 5 || title.trim() === team.title}>
            Save
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
            Cancel
          </Button>
        </form>
      ) : (
        <p className="font-semibold text-ink">{team.title}</p>
      )}
      {dialog}
    </Panel>
  );
}

function TeamStatus({ team, onDone }: { team: TeamDetail; onDone: (team: TeamDetail, message: string) => void }) {
  const { ask, dialog } = useReason(() => undefined);
  const next = team.status === "withdrawn" ? "forming" : "withdrawn";
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-3xl bg-white p-5 ring-1 ring-line">
      <p className="flex-1 text-sm text-muted">
        {team.status === "withdrawn" ? "This team was withdrawn. Bring it back if that was a mistake." : "Withdraw a team that will not continue. It stays in the records."}
      </p>
      <Button
        size="sm"
        variant={next === "withdrawn" ? "ghost" : "secondary"}
        className={next === "withdrawn" ? "text-critical" : ""}
        onClick={() =>
          ask({
            title: next === "withdrawn" ? `Withdraw ${team.code}?` : `Bring ${team.code} back?`,
            explanation: next === "withdrawn" ? "Its students become free to join other teams only if they are removed from it." : "It returns to forming.",
            confirm: next === "withdrawn" ? "Withdraw" : "Bring back",
            tone: next === "withdrawn" ? "danger" : "primary",
            run: async (reason) => onDone(await api.changeTeam(team.id, { status: next, reason }), next === "withdrawn" ? "Withdrawn." : "Back to forming."),
          })
        }
      >
        {next === "withdrawn" ? "Withdraw team" : "Bring back"}
      </Button>
      {dialog}
    </div>
  );
}

const TABS = [
  { key: "overview", label: "Overview" },
  { key: "marks", label: "Marks" },
  { key: "proposal", label: "Proposal" },
  { key: "progress", label: "Progress" },
  { key: "submissions", label: "Submissions" },
  { key: "notes", label: "Notes" },
] as const;
type TabKey = (typeof TABS)[number]["key"];

/** The open tab follows the address (#proposal, #progress…), so a notification can open the right one. */
function useTab(tabs: readonly { key: TabKey }[]): [TabKey, (tab: TabKey) => void] {
  const [tab, setTabState] = useState<TabKey>("overview");
  useEffect(() => {
    const read = () => {
      const hash = window.location.hash.replace("#", "");
      setTabState(tabs.some((item) => item.key === hash) ? (hash as TabKey) : "overview");
    };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
    // The list changes only with the reader's roles; re-read the address then.
  }, [tabs.map((item) => item.key).join()]); // eslint-disable-line react-hooks/exhaustive-deps
  const setTab = (next: TabKey) => {
    window.history.replaceState(null, "", next === "overview" ? window.location.pathname + window.location.search : `#${next}`);
    setTabState(next);
  };
  return [tab, setTab];
}

function TeamTabs({ tabs, tab, onTab }: { tabs: readonly { key: TabKey; label: string }[]; tab: TabKey; onTab: (tab: TabKey) => void }) {
  return (
    <nav aria-label="Team" className="-mt-2 mb-6 overflow-x-auto">
      <ul className="flex min-w-max gap-1 border-b border-line">
        {tabs.map((item) => (
          <li key={item.key}>
            <button
              type="button"
              aria-current={tab === item.key ? "page" : undefined}
              onClick={() => onTab(item.key)}
              className={`-mb-px inline-flex min-h-11 items-end border-b-2 px-3 pb-3 text-sm font-semibold transition-colors ${tab === item.key ? "border-brand-500 text-ink" : "border-transparent text-muted hover:text-ink"}`}
            >
              {item.label}
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
