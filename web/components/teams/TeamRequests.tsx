"use client";

import { useState } from "react";
import { Check, Crown, Send, Users, X } from "lucide-react";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Input, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { MyTeamRequests, TeamRequest, TeamRequestMember } from "@/lib/api/types";
import { PROGRAMMES } from "@/lib/bank";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

type Run = MyTeamRequests["runs"][number];

export const REQUEST_STATUS: Record<TeamRequest["status"], { label: string; tone: "slate" | "green" | "red" | "orange" | "sky" }> = {
  open: { label: "Being formed", tone: "orange" },
  submitted: { label: "With the coordinator", tone: "sky" },
  approved: { label: "Approved", tone: "green" },
  rejected: { label: "Not approved", tone: "red" },
  withdrawn: { label: "Withdrawn", tone: "slate" },
};
const MEMBER_STATUS: Record<TeamRequestMember["status"], { label: string; tone: "slate" | "green" | "red" | "orange" }> = {
  invited: { label: "Invited", tone: "orange" },
  accepted: { label: "Accepted", tone: "green" },
  declined: { label: "Declined", tone: "red" },
};
const LIVE = new Set(["open", "submitted"]);

/** Roll numbers as typed: one per line, or separated by commas or spaces. */
const rolls = (text: string) =>
  text
    .split(/[\s,;]+/)
    .map((roll) => roll.trim())
    .filter(Boolean);

/**
 * "Form your team" (docs/plan/07 §3): the leader lists the other members by roll number, each member accepts, the leader sends the
 * request, and the project coordinator approves it, which creates the team. Shown on My team when no team is chosen.
 */
export function TeamRequests() {
  const mine = useQuery("my-team-requests", api.myTeamRequests);
  const [done, setDone] = useState<string | null>(null);
  if (mine.error) return <Notice tone="error">{mine.error}</Notice>;
  if (!mine.data) return <Loading />;
  const changed = (message: string) => {
    setDone(message);
    mine.reload();
  };
  const { runs, requests } = mine.data;
  return (
    <>
      <PageHeader
        eyebrow="My team"
        title="Form your team"
        description="The leader lists the other members by roll number. Each member accepts here, then the leader sends the request to the project coordinator, who approves it and creates your team."
      />
      {done && (
        <div className="mb-6">
          <Notice tone="success">{done}</Notice>
        </div>
      )}
      {runs.length === 0 ? (
        <EmptyState title="No project to form a team for">Your department has not started a Major or Mini Project for your batch yet.</EmptyState>
      ) : (
        <div className="space-y-6">
          {runs.map((run) => (
            <RunTeam key={run.run_id} run={run} requests={requests.filter((request) => request.run_id === run.run_id)} onChange={changed} />
          ))}
        </div>
      )}
    </>
  );
}

function RunTeam({ run, requests, onChange }: { run: Run; requests: TeamRequest[]; onChange: (message: string) => void }) {
  const live = requests.filter((request) => LIVE.has(request.status) && request.my_status !== "declined");
  const leading = live.find((request) => request.i_lead);
  const joined = live.some((request) => !request.i_lead && request.my_status === "accepted");
  const invited = live.some((request) => request.my_status === "invited");
  const past = requests.filter((request) => !live.includes(request));
  const size =
    run.team_min === run.team_max ? `${run.team_max} students` : `${run.team_min} to ${run.team_max} students${run.team_preferred ? `, usually ${run.team_preferred}` : ""}`;
  return (
    <Panel
      title={run.run.includes(PROGRAMMES[run.programme]) ? run.run : `${PROGRAMMES[run.programme]}: ${run.run}`}
      description={
        <>
          A team has {size}.{" "}
          {run.open && run.closes_at ? `Team registration closes ${formatDateTime(run.closes_at)}.` : !run.team_code && "Team registration is not open."}
        </>
      }
    >
      <div className="space-y-5">
        {run.team_code ? (
          <Notice tone="success" title={`You're in team ${run.team_code}`} action={<ButtonLink href="/" size="sm">Open from Home</ButtonLink>}>
            Your project, mentor and their contacts are on your team&apos;s page.
          </Notice>
        ) : (
          <>
            {live.map((request) => (
              <RequestCard key={request.id} request={request} open={run.open} onChange={onChange} />
            ))}
            {!leading && !joined && !invited && run.open && <NewRequest run={run} onChange={onChange} />}
            {!leading && !joined && !run.open && live.length === 0 && (
              <p className="text-sm text-muted">Your department opens team registration and announces it. Until then, agree your team with your classmates.</p>
            )}
          </>
        )}
        {past.length > 0 && (
          <details className="rounded-2xl bg-surface p-4 text-sm">
            <summary className="cursor-pointer font-semibold text-navy-900">Earlier requests ({past.length})</summary>
            <ul className="mt-3 space-y-3">
              {past.map((request) => (
                <li key={request.id}>
                  <span className="flex flex-wrap items-center gap-2">
                    <Pill tone={REQUEST_STATUS[request.status].tone}>{REQUEST_STATUS[request.status].label}</Pill>
                    {request.my_status === "declined" && <Pill>You declined</Pill>}
                    <span className="text-muted">{request.members.map((member) => member.name).join(", ")}</span>
                  </span>
                  {request.decision_reason && <p className="mt-1 text-ink">Reason: {request.decision_reason}</p>}
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </Panel>
  );
}

function Members({ members }: { members: TeamRequestMember[] }) {
  return (
    <ul className="divide-y divide-line rounded-2xl ring-1 ring-line">
      {members.map((member) => (
        <li key={member.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
          <span className="min-w-0">
            <span className="flex items-center gap-1.5 font-semibold text-navy-900">
              {member.is_leader && <Crown aria-label="Leader" className="size-4 text-brand-600" />}
              {member.name}
            </span>
            <span className="text-muted">
              {member.roll_no ?? "No roll number"}
              {member.department && ` · ${member.department}`}
              {member.is_leader && " · Leader"}
            </span>
          </span>
          {!member.is_leader && <Pill tone={MEMBER_STATUS[member.status].tone}>{MEMBER_STATUS[member.status].label}</Pill>}
        </li>
      ))}
    </ul>
  );
}

function RequestCard({ request, open, onChange }: { request: TeamRequest; open: boolean; onChange: (message: string) => void }) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const act = async (key: string, run: () => Promise<unknown>, message: string) => {
    setBusy(key);
    setError(null);
    try {
      await run();
      onChange(message);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(null);
    }
  };
  const status = REQUEST_STATUS[request.status];
  const leader = request.members.find((member) => member.is_leader);
  const waiting = request.members.filter((member) => !member.is_leader && member.status !== "accepted");
  return (
    <div className="space-y-4 rounded-2xl bg-surface p-4 sm:p-5">
      <div className="flex flex-wrap items-center gap-2">
        <Pill tone={status.tone}>{status.label}</Pill>
        <span className="text-sm text-muted">
          {request.i_lead ? "You lead this team" : `${leader?.name ?? "A classmate"} leads this team`}
          {request.submitted_at && ` · sent ${formatDateTime(request.submitted_at)}`}
        </span>
      </div>
      {request.title && (
        <p className="text-sm">
          <span className="font-semibold text-navy-900">Working title:</span> {request.title}
        </p>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      {editing ? (
        <RequestForm
          request={request}
          onCancel={() => setEditing(false)}
          onSave={async (body) => {
            await api.changeTeamRequest(request.id, body);
            setEditing(false);
            onChange("Saved. New members get an invitation to accept.");
          }}
        />
      ) : (
        <Members members={request.members} />
      )}

      {!editing && request.my_status === "invited" && request.status === "open" && (
        <div className="flex flex-wrap items-center gap-3">
          <p className="w-full text-sm text-ink">{leader?.name} invited you to their team. Accept only if you have agreed to work together.</p>
          <Button pending={busy === "accept"} onClick={() => act("accept", () => api.respondTeamRequest(request.id, true), "You accepted. Your leader sends the request when everyone has.")}>
            <Check aria-hidden="true" className="size-4" />
            Accept
          </Button>
          <Button variant="secondary" pending={busy === "decline"} onClick={() => act("decline", () => api.respondTeamRequest(request.id, false), "You declined the invitation.")}>
            <X aria-hidden="true" className="size-4" />
            Decline
          </Button>
        </div>
      )}

      {!editing && request.i_lead && request.status === "open" && (
        <div className="space-y-3">
          {waiting.length > 0 ? (
            <p className="text-sm text-muted">
              Waiting for {waiting.map((member) => member.name).join(", ")}. Ask them to sign in and open My team. You can send the request once
              everyone has accepted{waiting.some((member) => member.status === "declined") ? "; remove anyone who declined with Change members" : ""}.
            </p>
          ) : (
            <p className="text-sm text-muted">Everyone has accepted. Send the request to your project coordinator.</p>
          )}
          <div className="flex flex-wrap gap-3">
            <Button
              disabled={!open || waiting.length > 0}
              pending={busy === "submit"}
              onClick={() => act("submit", () => api.submitTeamRequest(request.id), "Sent. Your project coordinator checks it and we tell you when it is decided.")}
            >
              <Send aria-hidden="true" className="size-4" />
              Send to the coordinator
            </Button>
            <Button variant="secondary" disabled={!open} onClick={() => setEditing(true)}>
              Change members
            </Button>
            <Button variant="ghost" pending={busy === "withdraw"} onClick={() => act("withdraw", () => api.withdrawTeamRequest(request.id), "Withdrawn. You can start a new request.")}>
              Withdraw
            </Button>
          </div>
        </div>
      )}

      {request.status === "submitted" && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-muted">Your project coordinator checks it and creates your team. We tell you when it is decided.</p>
          {request.i_lead && (
            <Button variant="ghost" size="sm" pending={busy === "withdraw"} onClick={() => act("withdraw", () => api.withdrawTeamRequest(request.id), "Withdrawn. You can start a new request.")}>
              Withdraw
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

type RequestBody = { members: string[]; title: string; size_exception_reason: string | null };

function RequestForm({
  request,
  run,
  onSave,
  onCancel,
}: {
  request?: TeamRequest;
  run?: Run;
  onSave: (body: RequestBody) => Promise<void>;
  onCancel?: () => void;
}) {
  const programme = request?.programme ?? run?.programme ?? "major";
  const preferred = request?.team_preferred ?? run?.team_preferred ?? null;
  const max = request?.team_max ?? run?.team_max ?? 4;
  const [members, setMembers] = useState(
    request?.members
      .filter((member) => !member.is_leader && member.status !== "declined")
      .map((member) => member.roll_no ?? "")
      .join("\n") ?? "",
  );
  const [title, setTitle] = useState(request?.title ?? "");
  const [reason, setReason] = useState(request?.size_exception_reason ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const size = rolls(members).length + 1;
  const needsReason = programme === "mini" && preferred !== null && size > preferred;
  return (
    <form
      className="space-y-4"
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        setError(null);
        try {
          await onSave({ members: rolls(members), title: title.trim(), size_exception_reason: needsReason ? reason.trim() || null : null });
        } catch (failure) {
          setError(errorMessage(failure));
        } finally {
          setBusy(false);
        }
      }}
    >
      {error && <Notice tone="error">{error}</Notice>}
      <Field
        id={`members-${request?.id ?? run?.run_id}`}
        label="Other members' roll numbers"
        hint={`One per line. You are the leader, so leave yourself out. With you, that makes ${size} of at most ${max}. Each of them needs an account: they register first if they have none.`}
      >
        <Textarea id={`members-${request?.id ?? run?.run_id}`} value={members} onChange={(e) => setMembers(e.target.value)} rows={4} />
      </Field>
      <Field id={`title-${request?.id ?? run?.run_id}`} label="Working title" optional hint="You can change it later; your mentor approves the final title.">
        <Input id={`title-${request?.id ?? run?.run_id}`} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
      </Field>
      {needsReason && (
        <Field id={`reason-${request?.id ?? run?.run_id}`} label={`Why ${size} students?`} hint={`Mini Project teams are ${preferred} students; more only in special cases.`}>
          <Textarea id={`reason-${request?.id ?? run?.run_id}`} value={reason} onChange={(e) => setReason(e.target.value)} required rows={3} />
        </Field>
      )}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" pending={busy}>
          <Users aria-hidden="true" className="size-4" />
          {request ? "Save changes" : "Invite them"}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}

function NewRequest({ run, onChange }: { run: Run; onChange: (message: string) => void }) {
  const [open, setOpen] = useState(false);
  if (!open)
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-surface p-4">
        <p className="text-sm text-ink">Are you leading your team? Start a request and invite the others. If a classmate leads, wait for their invitation here.</p>
        <Button onClick={() => setOpen(true)}>Start a team request</Button>
      </div>
    );
  return (
    <div className="rounded-2xl bg-surface p-4 sm:p-5">
      <RequestForm
        run={run}
        onCancel={() => setOpen(false)}
        onSave={async (body) => {
          await api.createTeamRequest({ run_id: run.run_id, ...body });
          setOpen(false);
          onChange("Invitations sent. When everyone has accepted, send the request to your coordinator.");
        }}
      />
    </div>
  );
}
