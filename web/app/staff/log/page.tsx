"use client";

import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { LogEntries } from "@/components/LogEntries";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import { count } from "@/lib/format";
import { ACTION_FILTERS } from "@/lib/log-words";
import { useQuery } from "@/lib/use-query";

/** The activity log (Phase 1 step 6 screen): who did what, when and why; scoped to the reader's departments. */
export default function LogPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <ActivityLog />
      </AppShell>
    </SignedIn>
  );
}

const PAGE = 50;

function ActivityLog() {
  const [action, setAction] = useState("");
  const [since, setSince] = useState("");
  const [page, setPage] = useState(0);
  const log = useQuery(JSON.stringify({ action, since, page }), () =>
    api.log({ action: action || undefined, since: since ? `${since}T00:00:00+05:30` : undefined, limit: PAGE, offset: page * PAGE }),
  );
  const total = log.data?.total ?? 0;

  return (
    <>
      <PageHeader eyebrow="Records" title="Activity log" description="Every change in the portal: who made it, when and why." />
      <div className="mb-6 flex items-start gap-3 rounded-2xl bg-navy-900 p-4 text-sm text-white/85">
        <ShieldCheck aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-brand-400" />
        <p>Entries can never be edited or removed, not even by developers. Each one is chained to the one before it, and the chain is checked every night.</p>
      </div>
      <div className="mb-6 grid gap-3 rounded-3xl bg-white p-4 ring-1 ring-line sm:grid-cols-2 sm:p-5 lg:max-w-2xl">
        <Field id="log-action" label="Show">
          <Select
            id="log-action"
            value={action}
            onChange={(event) => {
              setAction(event.target.value);
              setPage(0);
            }}
          >
            {ACTION_FILTERS.map((filter) => (
              <option key={filter.value} value={filter.value}>
                {filter.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="log-since" label="From">
          <Input
            id="log-since"
            type="date"
            value={since}
            onChange={(event) => {
              setSince(event.target.value);
              setPage(0);
            }}
          />
        </Field>
      </div>
      <div aria-live="polite">
        {log.error && (
          <Notice tone="error" action={<Button size="sm" variant="secondary" onClick={log.reload}>Try again</Button>}>
            {log.error}
          </Notice>
        )}
        {log.loading && !log.data && <Loading />}
        {log.data && (
          <>
            <p className="mb-3 text-sm font-semibold text-muted">{count(total, "entry", "entries")} · newest first</p>
            {log.data.items.length ? <LogEntries entries={log.data.items} /> : <EmptyState title="Nothing matches">Try another filter or an earlier date.</EmptyState>}
            {total > PAGE && (
              <nav aria-label="Pages" className="mt-5 flex flex-wrap items-center gap-3 text-sm">
                <Button size="sm" variant="secondary" disabled={page === 0} onClick={() => setPage((n) => n - 1)}>
                  Newer
                </Button>
                <span className="tabular text-muted">
                  {page * PAGE + 1}–{Math.min(total, (page + 1) * PAGE)} of {total.toLocaleString("en-IN")}
                </span>
                <Button size="sm" variant="secondary" disabled={(page + 1) * PAGE >= total} onClick={() => setPage((n) => n + 1)}>
                  Older
                </Button>
              </nav>
            )}
          </>
        )}
      </div>
    </>
  );
}
