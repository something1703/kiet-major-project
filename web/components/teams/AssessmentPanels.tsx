"use client";

import { useState } from "react";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Notice } from "@/components/ui/Notice";
import { Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { TeamDetail } from "@/lib/api/types";
import { groupName } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/** Staff: links to mark this team in its open phases (supervisors mark their component from here). */
export function MarkingLinks({ team }: { team: TeamDetail }) {
  const data = useQuery(`submissions-${team.id}`, () => api.teamSubmissions(team.id));
  const open = (data.data?.phases ?? []).filter((phase) => phase.state === "open");
  if (open.length === 0) return null;
  return (
    <Panel title="Marking" id="marking" description="Phases open for marking. You see only the parts you mark.">
      <div className="flex flex-wrap gap-3">
        {open.map((phase) => (
          <ButtonLink key={phase.id} href={`/staff/score/?phase=${phase.id}&team=${team.id}`} variant="primary">
            Mark {groupName(team.code)} · {phase.name}
          </ButtonLink>
        ))}
      </div>
    </Panel>
  );
}

type OutcomesData = Awaited<ReturnType<typeof api.teamOutcomes>>;

/** Semester 8 outcomes (Phase 4 step 8): the team claims, a mentor verifies; the best single one counts (cap 60). */
export function OutcomesPanel({ team }: { team: TeamDetail }) {
  const data = useQuery(`outcomes-${team.id}`, () => api.teamOutcomes(team.id));
  const [rule, setRule] = useState("");
  const [title, setTitle] = useState("");
  const [evidence, setEvidence] = useState("");
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  if (team.programme !== "major" || !data.data) return null;
  const d: OutcomesData = data.data;
  if (!d.outcomes.length && !d.can_claim) return null;
  return (
    <Panel title="Outcomes (Semester 8)" id="outcomes" description={`Counted: ${Number(d.counted)} of 60. Only the highest single verified outcome counts.`}>
      <ul className="space-y-3">
        {d.outcomes.map((o) => (
          <OutcomeRow key={o.id} outcome={o} canVerify={d.can_verify} onChange={data.setData} />
        ))}
      </ul>
      {d.can_claim && (
        <form
          className="mt-4 space-y-3 rounded-2xl bg-surface p-4"
          onSubmit={async (event) => {
            event.preventDefault();
            setError(null);
            try {
              data.setData(await api.claimOutcome(team.id, { rule_id: rule, title: title.trim(), venue_or_number: evidence.trim() || null, url: url.trim() || null }));
              setTitle("");
              setEvidence("");
              setUrl("");
            } catch (failure) {
              setError(errorMessage(failure));
            }
          }}
        >
          <Field id="oc-rule" label="What it is">
            <Select id="oc-rule" required value={rule} onChange={(event) => setRule(event.target.value)}>
              <option value="">Choose</option>
              {d.rules.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="oc-title" label="Title">
            <Input id="oc-title" required value={title} onChange={(event) => setTitle(event.target.value)} />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id="oc-evidence" label="Venue, DOI or patent number" optional>
              <Input id="oc-evidence" value={evidence} onChange={(event) => setEvidence(event.target.value)} />
            </Field>
            <Field id="oc-url" label="Link" optional>
              <Input id="oc-url" type="url" value={url} onChange={(event) => setUrl(event.target.value)} />
            </Field>
          </div>
          {error && <Notice tone="error">{error}</Notice>}
          <Button type="submit" disabled={!rule || !title.trim()}>
            Claim outcome
          </Button>
        </form>
      )}
    </Panel>
  );
}

function OutcomeRow({ outcome, canVerify, onChange }: { outcome: OutcomesData["outcomes"][number]; canVerify: boolean; onChange: (data: OutcomesData) => void }) {
  const [marks, setMarks] = useState("");
  const [remark, setRemark] = useState("");
  const [error, setError] = useState<string | null>(null);
  const decide = async (decision: "verify" | "return") => {
    setError(null);
    try {
      onChange(await api.verifyOutcome(outcome.id, { decision, marks: outcome.judged && decision === "verify" ? marks : null, remark: remark.trim() || null }));
    } catch (failure) {
      setError(errorMessage(failure));
    }
  };
  return (
    <li className="rounded-2xl bg-surface p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>
          <span className="font-semibold text-ink">{outcome.title}</span> <span className="text-muted">· {outcome.rule}</span>
        </span>
        <Pill tone={outcome.state === "verified" ? "green" : outcome.state === "returned" ? "orange" : "sky"}>
          {outcome.state === "verified" ? `Verified · ${Number(outcome.marks)}` : outcome.state}
        </Pill>
      </div>
      <p className="mt-1 text-muted">{[outcome.venue_or_number, outcome.url].filter(Boolean).join(" · ")}</p>
      {outcome.remark && <p className="mt-1 text-ink">{outcome.remark}</p>}
      {canVerify && outcome.state === "claimed" && (
        <div className="mt-3 space-y-2">
          {outcome.judged && (
            <Field id={`oc-m-${outcome.id}`} label="Marks (0 to 60, your judgement)">
              <Input id={`oc-m-${outcome.id}`} inputMode="decimal" value={marks} onChange={(event) => setMarks(event.target.value)} className="max-w-32" />
            </Field>
          )}
          <Field id={`oc-r-${outcome.id}`} label="Remark" optional={!outcome.judged}>
            <Textarea id={`oc-r-${outcome.id}`} className="min-h-16" value={remark} onChange={(event) => setRemark(event.target.value)} />
          </Field>
          {error && <Notice tone="error">{error}</Notice>}
          <div className="flex gap-2">
            <Button size="sm" onClick={() => void decide("verify")}>
              Verify
            </Button>
            <Button size="sm" variant="secondary" onClick={() => void decide("return")}>
              Return
            </Button>
          </div>
        </div>
      )}
    </li>
  );
}
