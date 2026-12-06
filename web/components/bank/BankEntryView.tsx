"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { ChevronLeft, PencilLine, Send } from "lucide-react";
import { LogEntries } from "@/components/LogEntries";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, Pill } from "@/components/ui/Page";
import { ApiError, api, errorMessage } from "@/lib/api/client";
import type { BankEntryDetail, RoleName, SimilarTitle } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { CATEGORIES, OUTCOMES, OUTSIDE_SOURCES, PROGRAMMES, SDGS, SOURCES, TAGS, alike } from "@/lib/bank";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import { bankBase, StatusPill, type BankArea } from "./BankList";
import { SimilarTitles } from "./SimilarTitles";

const LOG_READERS: RoleName[] = ["super_admin", "dean", "dept_admin", "project_coordinator"];
const JUSTIFICATION_MIN = 30;

/** One Project Bank entry (Phase 2 step 2): what it is, where it stands, and the actions the reader may take now. */
export function BankEntryView({ area, id }: { area: BankArea; id: string | null }) {
  const entry = useQuery(id ? `bank-${id}` : null, () => api.bankEntry(id ?? ""));
  const base = bankBase(area);
  if (!id) return <Notice tone="error">No entry was chosen. Go back to the Project Bank and choose one.</Notice>;
  if (entry.error) {
    return (
      <Notice tone="error" action={<ButtonLink href={base} size="sm">Back to the bank</ButtonLink>}>
        {entry.error}
      </Notice>
    );
  }
  if (!entry.data) return <Loading />;
  return <Entry area={area} entry={entry.data} onChange={entry.setData} />;
}

function Entry({ area, entry, onChange }: { area: BankArea; entry: BankEntryDetail; onChange: (entry: BankEntryDetail) => void }) {
  const me = useMe();
  const base = bankBase(area);
  const mine = entry.proposed_by_id === me.person.id;
  const [done, setDone] = useState<string | null>(null);
  const [retiring, setRetiring] = useState(false);
  const changed = (next: BankEntryDetail, message: string) => {
    onChange(next);
    setDone(message);
  };

  return (
    <>
      <Link href={base} className="mb-4 inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:underline">
        <ChevronLeft aria-hidden="true" className="size-4" /> {area === "student" ? "Project ideas" : "Project Bank"}
      </Link>
      <PageHeader
        eyebrow={`${entry.code} · ${PROGRAMMES[entry.programme]}`}
        title={entry.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <StatusPill status={entry.status} />
            {entry.tags.map((tag) => (
              <Pill key={tag}>{TAGS[tag] ?? tag}</Pill>
            ))}
          </span>
        }
        actions={
          <>
            {entry.can_edit && (
              <ButtonLink href={`${base}edit/?id=${entry.id}`} variant="secondary">
                <PencilLine aria-hidden="true" className="size-4" /> Edit
              </ButtonLink>
            )}
            {entry.can_retire && (
              <Button variant="ghost" onClick={() => setRetiring(true)}>
                Retire
              </Button>
            )}
          </>
        }
      />

      <div className="space-y-6">
        <div aria-live="polite">{done && <Notice tone="success">{done}</Notice>}</div>
        <StateNotice entry={entry} mine={mine} />
        {entry.can_submit && <SubmitPanel key={entry.status} entry={entry} base={base} onDone={changed} />}
        {entry.can_review && <ReviewPanel key={`${entry.status}-${entry.recommended_by}`} entry={entry} onDone={changed} />}

        <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
          <div className="space-y-6">
            <Panel title="Problem statement" id="problem">
              {entry.problem_statement ? (
                <p className="whitespace-pre-line leading-relaxed text-ink">{entry.problem_statement}</p>
              ) : (
                <p className="text-muted">Not written yet.</p>
              )}
            </Panel>
            <Panel title="Expected outcomes" id="outcomes">
              {entry.expected_outcomes.length ? (
                <ul className="flex flex-wrap gap-2">
                  {entry.expected_outcomes.map((outcome) => (
                    <li key={outcome}>
                      <Pill tone="sky">{OUTCOMES[outcome] ?? outcome}</Pill>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted">None chosen yet.</p>
              )}
            </Panel>
            {(entry.similarity_reason || entry.overrides.length > 0) && <RepeatCheck entry={entry} />}
          </div>
          <Panel title="About this idea" id="about">
            <dl className="space-y-4 text-sm">
              <Fact label="Department">{entry.department}</Fact>
              <Fact label="Source">{SOURCES[entry.source] ?? entry.source}</Fact>
              {OUTSIDE_SOURCES.includes(entry.source) && <Fact label="Suggested by">{entry.external_source || "Not given yet"}</Fact>}
              <Fact label="Category">{CATEGORIES[entry.category] ?? entry.category}</Fact>
              <Fact label="Domain">{entry.domain || "Not given yet"}</Fact>
              <Fact label="Skills needed">{entry.required_skills.length ? entry.required_skills.join(", ") : "None listed"}</Fact>
              <Fact label="SDGs">
                {entry.sdg_not_applicable
                  ? "Not applicable"
                  : entry.sdgs.length
                    ? entry.sdgs.map((goal) => `${goal}. ${SDGS[goal - 1]}`).join("; ")
                    : "Not chosen yet"}
              </Fact>
              <Fact label="Expert faculty">{entry.expert_faculty.length ? entry.expert_faculty.map((person) => person.name).join(", ") : "None named"}</Fact>
              {entry.industry_mentor && (
                <Fact label="Industry mentor">
                  {entry.industry_mentor.name}
                  {entry.industry_mentor.organisation && `, ${entry.industry_mentor.organisation}`}
                </Fact>
              )}
              {entry.interdisciplinary && <Fact label="Interdisciplinary">Yes, with {entry.participating_departments.length} other department(s)</Fact>}
              {entry.committee && <Fact label="Committee">{entry.committee}</Fact>}
              <Fact label="Teams that may take it">{entry.max_teams}</Fact>
              <Fact label="Proposed by">{entry.proposed_by ?? "Not recorded"}</Fact>
              <Fact label="Added">{formatDateTime(entry.created_at)}</Fact>
            </dl>
          </Panel>
        </div>

        {area === "staff" && <History entry={entry} />}
      </div>

      <ReasonDialog
        open={retiring}
        title="Retire this entry?"
        explanation="It will no longer be offered to teams. It stays in the bank for history and for the repeat check."
        confirmLabel="Retire entry"
        tone="danger"
        onClose={() => setRetiring(false)}
        onConfirm={async (reason) => changed(await api.retireBankEntry(entry.id, reason), "Retired. It is no longer offered to teams.")}
      />
    </>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wider text-muted">{label}</dt>
      <dd className="mt-0.5 text-ink">{children}</dd>
    </div>
  );
}

/** Where the entry stands, in one sentence, and what happens next. */
function StateNotice({ entry, mine }: { entry: BankEntryDetail; mine: boolean }) {
  const by = entry.reviewed_by ? ` by ${entry.reviewed_by}` : "";
  switch (entry.status) {
    case "draft":
      return mine ? (
        <Notice title="Only you can see this draft">Send it for review when it is ready. Reviewers see it from then on.</Notice>
      ) : null;
    case "returned":
      return (
        <Notice tone="warning" title={`Returned${by}`}>
          {entry.review_remark}
          {mine && <p className="mt-1">Change what the remark asks for, then send it again.</p>}
        </Notice>
      );
    case "rejected":
      return (
        <Notice tone="error" title={`Rejected${by}`}>
          {entry.review_remark}
        </Notice>
      );
    case "submitted":
    case "in_review":
      if (entry.awaiting_dean)
        return (
          <Notice title={`Recommended by ${entry.recommended_by}`}>
            {entry.review_remark && <p>{entry.review_remark}</p>}
            The Dean approves this student topic next.
          </Notice>
        );
      return (
        <Notice title={entry.status === "in_review" ? "With the department for technical review" : "Waiting for review"}>
          {mine ? "Reviewers in your department have it. You'll see their decision here." : "A reviewer in the department decides on it."}
        </Notice>
      );
    case "approved":
      return entry.reviewed_by ? (
        <Notice tone="success" title={`Approved${by}`}>
          {entry.review_remark || "It can be allocated to teams."}
        </Notice>
      ) : null;
    case "retired":
      return <Notice title="Retired">No longer offered to teams. Kept for history and the repeat check.</Notice>;
  }
}

/** Send for review. A title like an earlier one needs an academic justification first (§15.2). */
function SubmitPanel({ entry, base, onDone }: { entry: BankEntryDetail; base: string; onDone: (entry: BankEntryDetail, message: string) => void }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [similar, setSimilar] = useState<SimilarTitle[] | null>(null);
  const [justification, setJustification] = useState(entry.similarity_reason ?? "");

  async function send(reason?: string) {
    setPending(true);
    setError(null);
    try {
      const next = await api.submitBankEntry(entry.id, reason);
      onDone(next, next.status === "in_review" ? "Sent. The department reviews ideas from outside KIET technically first." : "Sent for review.");
    } catch (failure) {
      if (failure instanceof ApiError && failure.code === "similar") {
        setSimilar(await api.similarTitles(entry.title, entry.id).catch(() => []));
      } else {
        setError(errorMessage(failure));
      }
    } finally {
      setPending(false);
    }
  }

  const short = justification.trim().length < JUSTIFICATION_MIN;
  return (
    <Panel
      title={entry.status === "returned" ? "Send it again" : "Ready to send?"}
      id="submit"
      description="Reviewers check the required fields, the outcomes and whether the idea repeats an earlier project."
    >
      {similar ? (
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (!short) void send(justification.trim());
          }}
        >
          <Notice tone="warning" title="This title looks like earlier projects">
            KIET does not repeat projects without a substantial academic justification. Change the title, or explain what is new.
          </Notice>
          {similar.length > 0 && <SimilarTitles matches={similar} limit={3} />}
          <Field
            id="justification"
            label="Academic justification"
            hint={`What this project does that the earlier ones did not. At least ${JUSTIFICATION_MIN} characters; the reviewer reads it.`}
          >
            <Textarea id="justification" value={justification} onChange={(event) => setJustification(event.target.value)} aria-describedby="justification-hint" />
          </Field>
          {error && <Notice tone="error">{error}</Notice>}
          <div className="flex flex-wrap gap-3">
            <Button type="submit" pending={pending} disabled={short}>
              <Send aria-hidden="true" className="size-4" /> Send with this justification
            </Button>
            <ButtonLink href={`${base}edit/?id=${entry.id}`} variant="ghost">
              Change the title instead
            </ButtonLink>
          </div>
        </form>
      ) : (
        <div className="space-y-4">
          {error && <Notice tone="error">{error}</Notice>}
          <Button pending={pending} onClick={() => void send(entry.similarity_reason ?? undefined)}>
            <Send aria-hidden="true" className="size-4" /> Send for review
          </Button>
        </div>
      )}
    </Panel>
  );
}

/** Approve, return or reject, with a remark the proposer reads. */
function ReviewPanel({ entry, onDone }: { entry: BankEntryDetail; onDone: (entry: BankEntryDetail, message: string) => void }) {
  const [remark, setRemark] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const similar = useQuery(`similar-${entry.id}-${entry.title}`, () => api.similarTitles(entry.title, entry.id));
  const repeats = similar.data ?? [];
  // Approving a repeat needs the override right and the proposer's justification (§15.2); the server checks both too.
  const unjustified = repeats.length > 0 && !entry.similarity_reason;
  const blocked = repeats.length > 0 && (!entry.can_override_similarity || unjustified);
  const studentTopic = entry.programme === "mini" && entry.source === "student";

  async function decide(decision: "approve" | "return" | "reject") {
    if (decision !== "approve" && remark.trim().length < 10) {
      setError("Write a remark of at least 10 characters first. The proposer reads it.");
      return;
    }
    setPending(decision);
    setError(null);
    try {
      const next = await api.reviewBankEntry(entry.id, decision, remark.trim());
      const message =
        decision === "return"
          ? "Returned to the proposer with your remark."
          : decision === "reject"
            ? "Rejected. The proposer sees your remark."
            : next.status === "approved"
              ? "Approved. It can now be allocated to teams."
              : "Recommended. The Dean approves it next.";
      onDone(next, message);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(null);
    }
  }

  return (
    <Panel
      title={entry.awaiting_dean ? "Dean's approval" : "Your review"}
      id="review"
      description={
        studentTopic && !entry.awaiting_dean
          ? "A student topic: your approval is a recommendation, then the Dean approves it."
          : "Return it if the proposer can fix it; reject it if the idea should not go ahead."
      }
    >
      <div className="space-y-4">
        {repeats.length > 0 && (
          <div className="space-y-3 rounded-2xl bg-amber-50 p-4 ring-1 ring-amber-100">
            <p className="text-sm font-semibold text-amber-900">
              The title looks like {repeats.length === 1 ? "an earlier project" : `${repeats.length} earlier projects`}.{" "}
              {!entry.can_override_similarity
                ? "A coordinator, department admin or Dean approves it; you can still return or reject it."
                : unjustified
                  ? "The proposer has not explained what is new. Return it so they can add an academic justification."
                  : "Approving it records the proposer's justification as an exception to the no-repeat rule."}
            </p>
            <SimilarTitles matches={repeats} />
            {entry.similarity_reason && (
              <blockquote className="border-l-4 border-amber-300 pl-3 text-sm text-amber-950">
                <span className="font-semibold">Justification: </span>
                {entry.similarity_reason}
              </blockquote>
            )}
          </div>
        )}
        <Field id="remark" label="Remark" hint="Needed to return or reject (at least 10 characters). Optional when you approve.">
          <Textarea id="remark" value={remark} onChange={(event) => setRemark(event.target.value)} aria-describedby="remark-hint" />
        </Field>
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex flex-wrap gap-3">
          <Button pending={pending === "approve"} disabled={Boolean(pending) || blocked} onClick={() => void decide("approve")}>
            {studentTopic && !entry.awaiting_dean ? "Recommend" : "Approve"}
          </Button>
          <Button variant="secondary" pending={pending === "return"} disabled={Boolean(pending)} onClick={() => void decide("return")}>
            Return to proposer
          </Button>
          <Button variant="ghost" pending={pending === "reject"} disabled={Boolean(pending)} onClick={() => void decide("reject")} className="text-critical">
            Reject
          </Button>
        </div>
      </div>
    </Panel>
  );
}

function RepeatCheck({ entry }: { entry: BankEntryDetail }) {
  return (
    <Panel title="Repeat check" id="repeat" description="Similar earlier titles, and why this one went ahead (§15.2).">
      {entry.similarity_reason && (
        <blockquote className="border-l-4 border-line pl-3 text-sm text-ink">
          <span className="font-semibold">Proposer&apos;s justification: </span>
          {entry.similarity_reason}
        </blockquote>
      )}
      {entry.overrides.length > 0 && (
        <ul className="mt-4 space-y-2 text-sm">
          {entry.overrides.map((override) => (
            <li key={override.matched_ref} className="rounded-2xl bg-surface p-3">
              <span className="font-semibold text-ink">{override.matched_title}</span>
              <span className="block text-xs text-muted">
                {override.matched_ref.replace(/^bank:/, "")} · {alike(override.score)} · exception approved by {override.approved_by}, {formatDateTime(override.created_at)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function History({ entry }: { entry: BankEntryDetail }) {
  const me = useMe();
  const allowed = me.person.roles.some((role) => LOG_READERS.includes(role.role));
  const log = useQuery(allowed ? `log-bank-${entry.id}-${entry.updated_at}` : null, () => api.log({ entity_type: "bank_entry", entity_id: entry.id, limit: 30 }));
  if (!allowed) return null;
  return (
    <section aria-labelledby="history">
      <h2 id="history" className="mb-3 font-display text-lg font-bold text-navy-900">
        History
      </h2>
      {log.error && <Notice tone="error">{log.error}</Notice>}
      {log.loading && !log.data && <Loading />}
      {log.data &&
        (log.data.items.length ? (
          <LogEntries entries={log.data.items} />
        ) : (
          <p className="rounded-2xl bg-white p-4 text-sm text-muted ring-1 ring-line">Nothing recorded yet.</p>
        ))}
    </section>
  );
}
