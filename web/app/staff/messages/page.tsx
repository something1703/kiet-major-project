"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Send } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { MessageAudience } from "@/lib/api/types";
import { count, formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

type Kind = MessageAudience["kind"];
const KINDS: { key: Exclude<Kind, "teams">; label: string }[] = [
  { key: "run_no_team", label: "Students of a run without a team" },
  { key: "run_all", label: "Every student of a run" },
  { key: "section", label: "A section" },
  { key: "batch", label: "A batch" },
  { key: "department", label: "The whole department" },
];

/** Messages (docs/plan/07 §5): one notice to many students, in their portal notifications and by email. */
export default function MessagesPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <Messages />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function Messages() {
  const history = useQuery("messages", api.messages);
  return (
    <>
      <PageHeader
        eyebrow="Students"
        title="Messages"
        description="Tell many students at once: each gets it in their notifications on the portal and by email. Use it for deadlines, registration and changes of plan."
      />
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[1.1fr_1fr]">
        <Compose onSent={history.reload} />
        <Panel title="Sent" description="Messages you and your department have sent.">
          {history.error && <Notice tone="error">{history.error}</Notice>}
          {!history.data && !history.error && <Loading />}
          {history.data && history.data.length === 0 && <EmptyState title="Nothing sent yet">Messages you send appear here.</EmptyState>}
          {history.data && history.data.length > 0 && (
            <TableFrame label="Sent messages" minWidth="min-w-[520px]">
              <thead>
                <tr>
                  <th className={thClass}>Message</th>
                  <th className={thClass}>To</th>
                  <th className={thClass}>Sent</th>
                </tr>
              </thead>
              <tbody>
                {history.data.map((message) => (
                  <tr key={message.id}>
                    <td className={tdClass}>
                      <span className="font-semibold text-navy-900">{message.title}</span>
                      <span className="mt-0.5 line-clamp-2 block text-xs text-muted">{message.body}</span>
                    </td>
                    <td className={tdClass}>
                      {message.to}
                      <span className="block text-xs text-muted">{count(message.recipients, "student")}</span>
                    </td>
                    <td className={`${tdClass} whitespace-nowrap`}>
                      {formatDateTime(message.sent_at)}
                      <span className="block text-xs text-muted">{message.sent_by}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </TableFrame>
          )}
        </Panel>
      </div>
    </>
  );
}

function Compose({ onSent }: { onSent: () => void }) {
  const params = useSearchParams();
  const askedKind = KINDS.find((kind) => kind.key === params.get("audience"))?.key;
  const [kind, setKind] = useState<Exclude<Kind, "teams">>(askedKind ?? "run_no_team");
  const [choice, setChoice] = useState(params.get("run") ?? "");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const runs = useQuery(kind.startsWith("run") ? "message-runs" : null, () => api.registrationWindows());
  const sections = useQuery(kind === "section" ? "message-sections" : null, () => api.sections());
  const batches = useQuery(kind === "batch" ? "message-batches" : null, () => api.batches());
  const departments = useQuery(kind === "department" ? "message-departments" : null, api.departments);
  const options: { value: string; label: string }[] =
    kind === "section"
      ? (sections.data ?? []).map((section) => ({ value: section.id, label: section.label }))
      : kind === "batch"
        ? (batches.data ?? []).map((batch) => ({ value: batch.id, label: batch.name }))
        : kind === "department"
          ? (departments.data ?? []).filter((department) => department.active).map((department) => ({ value: String(department.id), label: `${department.code}: ${department.name}` }))
          : (runs.data ?? []).map((run) => ({ value: run.run_id, label: `${run.department} · ${run.run}` }));
  const chosen = options.some((option) => option.value === choice) ? choice : (options[0]?.value ?? "");
  const audience: MessageAudience | null = !chosen
    ? null
    : kind === "department"
      ? { kind, department_id: Number(chosen) }
      : kind === "batch"
        ? { kind, batch_id: chosen }
        : kind === "section"
          ? { kind, section_id: chosen }
          : { kind, run_id: chosen };
  const preview = useQuery(audience ? `message-preview-${JSON.stringify(audience)}` : null, () => api.previewMessage(audience as MessageAudience));
  const loadingOptions = [runs, sections, batches, departments].some((query) => query.loading);
  const optionsError = [runs, sections, batches, departments].find((query) => query.error)?.error;

  return (
    <Panel title="New message">
      <form
        className="space-y-4"
        onSubmit={async (event) => {
          event.preventDefault();
          if (!audience) return;
          setBusy(true);
          setError(null);
          setDone(null);
          try {
            const sent = await api.sendMessage({ audience, title: title.trim(), body: body.trim(), link: link.trim() || null });
            setDone(`Sent to ${count(sent.recipients, "student")} (${sent.to}).`);
            setTitle("");
            setBody("");
            setLink("");
            onSent();
          } catch (failure) {
            setError(errorMessage(failure));
          } finally {
            setBusy(false);
          }
        }}
      >
        {done && <Notice tone="success">{done}</Notice>}
        {(error || optionsError) && <Notice tone="error">{error ?? optionsError}</Notice>}
        <div className="grid grid-cols-1 gap-4">
          <Field id="message-kind" label="Send to">
            <Select id="message-kind" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
              {KINDS.map((option) => (
                <option key={option.key} value={option.key}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="message-choice" label={kind === "section" ? "Section" : kind === "batch" ? "Batch" : kind === "department" ? "Department" : "Programme run"}>
            <Select id="message-choice" value={chosen} onChange={(e) => setChoice(e.target.value)} disabled={options.length === 0}>
              {options.length === 0 && <option value="">{loadingOptions ? "Loading…" : "Nothing to choose"}</option>}
              {options.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <p role="status" className="text-sm font-semibold text-navy-900">
          {preview.error ? (
            <span className="text-critical">{preview.error}</span>
          ) : preview.data ? (
            `Goes to ${count(preview.data.recipients, "student")}: ${preview.data.label}.`
          ) : audience ? (
            "Counting students…"
          ) : (
            ""
          )}
        </p>
        <Field id="message-title" label="Subject" hint="Say what it is about, e.g. Team registration closes on Friday.">
          <Input id="message-title" value={title} onChange={(e) => setTitle(e.target.value)} required minLength={5} maxLength={120} />
        </Field>
        <Field id="message-body" label="Message" hint="Say what happened and what students should do next.">
          <Textarea id="message-body" value={body} onChange={(e) => setBody(e.target.value)} required maxLength={2000} rows={6} />
        </Field>
        <Field id="message-link" label="Link to a portal page" optional hint="For example /team/ to form a team or /schedule/ for the agenda.">
          <Input id="message-link" value={link} onChange={(e) => setLink(e.target.value)} maxLength={200} placeholder="/team/" />
        </Field>
        <Button type="submit" pending={busy} disabled={!audience || !preview.data || preview.data.recipients === 0}>
          <Send aria-hidden="true" className="size-4" />
          {preview.data ? `Send to ${count(preview.data.recipients, "student")}` : "Send"}
        </Button>
      </form>
    </Panel>
  );
}
