"use client";

import { useState } from "react";
import { Database, ShieldCheck } from "lucide-react";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Textarea } from "@/components/ui/form";
import { Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { errorMessage } from "@/lib/api/client";
import { consoleApi, type FixResult, type QueryResult } from "@/lib/api/console";

/**
 * The developer console (Phase 5 step 3; projects-dev.kiet.edu behind Cloudflare Access). Read queries, previewed data
 * fixes with a reason, jobs, table sizes, log verification. Everything here is in the activity log.
 */
export default function ConsolePage() {
  return (
    <SignedIn area="staff">
      <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
        <Console />
      </main>
    </SignedIn>
  );
}

type Tab = "read" | "fix" | "jobs" | "health";

function Console() {
  const [open, setOpen] = useState(consoleApi.isOpen());
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("read");
  if (!open)
    return (
      <>
        <PageHeader eyebrow="Developers" title="Developer console" description="For the portal's developers only. A console session lasts one hour; everything you run is logged." />
        {error && <Notice tone="error">{error}</Notice>}
        <Button
          className="mt-4"
          onClick={async () => {
            setError(null);
            try {
              await consoleApi.open();
              setOpen(true);
            } catch (failure) {
              setError(errorMessage(failure));
            }
          }}
        >
          <ShieldCheck aria-hidden="true" className="size-4" /> Open the console
        </Button>
      </>
    );
  return (
    <>
      <PageHeader eyebrow="Developers" title="Developer console" description="Read mode runs as a read-only database user. Data fixes need a reason, a preview, then a commit." />
      <div role="group" aria-label="Console tools" className="mb-6 flex flex-wrap gap-2">
        {(
          [
            ["read", "Read"],
            ["fix", "Data fix"],
            ["jobs", "Jobs"],
            ["health", "Health and log"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={tab === key}
            onClick={() => setTab(key)}
            className={`min-h-11 rounded-full px-5 text-sm font-semibold ${tab === key ? "bg-navy-900 text-white" : "bg-white text-navy-900 ring-1 ring-line"}`}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "read" && <Read />}
      {tab === "fix" && <Fix />}
      {tab === "jobs" && <Jobs />}
      {tab === "health" && <Health />}
    </>
  );
}

function Grid({ columns, rows }: { columns: string[]; rows: unknown[][] }) {
  return (
    <TableFrame label="Results" minWidth="min-w-max">
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c} scope="col" className={thClass}>
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>
            {row.map((cell, j) => (
              <td key={j} className={`${tdClass} max-w-xs truncate font-mono text-xs`}>
                {cell === null ? <span className="text-muted">null</span> : String(cell)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </TableFrame>
  );
}

function Read() {
  const [sql, setSql] = useState("select code, name, active from department order by code");
  const [result, setResult] = useState<QueryResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  return (
    <Panel title="Read" id="read" description="One SELECT at a time; 10 seconds; at most 5,000 rows.">
      <form
        className="space-y-3"
        onSubmit={async (event) => {
          event.preventDefault();
          setPending(true);
          setError(null);
          try {
            setResult(await consoleApi.query(sql));
          } catch (failure) {
            setError(errorMessage(failure));
          } finally {
            setPending(false);
          }
        }}
      >
        <Field id="sql-read" label="SQL">
          <Textarea id="sql-read" className="min-h-32 font-mono text-sm" value={sql} onChange={(event) => setSql(event.target.value)} spellCheck={false} />
        </Field>
        <Button type="submit" pending={pending}>
          <Database aria-hidden="true" className="size-4" /> Run
        </Button>
      </form>
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {result && (
        <div className="mt-4 space-y-2">
          <p className="text-sm text-muted">
            {result.rows.length} rows{result.truncated ? " (first 5,000)" : ""} · {result.ms} ms
          </p>
          <Grid columns={result.columns} rows={result.rows} />
        </div>
      )}
    </Panel>
  );
}

function Fix() {
  const [sql, setSql] = useState("");
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<FixResult | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = async (commit: boolean) => {
    setError(null);
    setDone(null);
    try {
      if (commit && preview) {
        const result = await consoleApi.commit(sql, reason, preview.count, preview.token);
        setDone(`Committed: ${result.count} rows changed, logged with your reason.`);
        setPreview(null);
      } else {
        setPreview(await consoleApi.preview(sql, reason));
      }
    } catch (failure) {
      setError(errorMessage(failure));
    }
  };
  return (
    <Panel title="Data fix" id="fix" description="One INSERT, UPDATE or DELETE. Preview shows what it would change and rolls back; Commit runs it again and keeps it only if the same rows change.">
      <div className="space-y-3">
        <Field id="sql-fix" label="SQL">
          <Textarea
            id="sql-fix"
            className="min-h-28 font-mono text-sm"
            value={sql}
            onChange={(event) => {
              setSql(event.target.value);
              setPreview(null);
            }}
            spellCheck={false}
          />
        </Field>
        <Field id="fix-reason" label="Reason" hint="Kept in the activity log with the statement. At least 10 characters.">
          <Input
            id="fix-reason"
            value={reason}
            onChange={(event) => {
              setReason(event.target.value);
              setPreview(null);
            }}
            aria-describedby="fix-reason-hint"
          />
        </Field>
        <div className="flex flex-wrap gap-3">
          <Button variant="secondary" onClick={() => void run(false)} disabled={!sql.trim() || reason.trim().length < 10}>
            Preview
          </Button>
          {preview && (
            <Button variant="danger" onClick={() => void run(true)}>
              Commit {preview.count} rows
            </Button>
          )}
        </div>
        {done && <Notice tone="success">{done}</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
        {preview && (
          <>
            <Notice tone="warning" title={`This would change ${preview.count} rows`}>
              Nothing is saved yet. Check the rows below, then commit or change the statement.
            </Notice>
            {preview.columns.length > 0 && <Grid columns={preview.columns} rows={preview.rows} />}
          </>
        )}
      </div>
    </Panel>
  );
}

function Jobs() {
  const [data, setData] = useState<Awaited<ReturnType<typeof consoleApi.jobs>> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = async () => {
    setError(null);
    try {
      setData(await consoleApi.jobs());
    } catch (failure) {
      setError(errorMessage(failure));
    }
  };
  return (
    <Panel title="Jobs" id="jobs" actions={<Button size="sm" variant="secondary" onClick={() => void load()}>Refresh</Button>}>
      {error && <Notice tone="error">{error}</Notice>}
      {!data && <p className="text-sm text-muted">Refresh to load the queue.</p>}
      {data && (
        <div className="space-y-4">
          <p className="text-sm">
            {Object.entries(data.counts)
              .map(([status, count]) => `${status}: ${count}`)
              .join(" · ") || "No jobs"}
          </p>
          <ul className="space-y-2">
            {data.failed.map((job) => (
              <li key={job.id} className="rounded-2xl bg-surface p-3 text-sm">
                <p className="font-semibold">
                  #{job.id} {job.kind} · {job.attempts} attempts
                </p>
                <p className="font-mono text-xs text-critical">{job.error}</p>
                <div className="mt-2 flex gap-2">
                  {(["retry", "give_up"] as const).map((action) => (
                    <Button
                      key={action}
                      size="sm"
                      variant="ghost"
                      onClick={async () => {
                        const reason = window.prompt("Reason (kept in the log)") ?? "";
                        if (reason.trim().length < 10) return setError("Give a reason of at least 10 characters.");
                        try {
                          await consoleApi.jobAction(job.id, action, reason.trim());
                          await load();
                        } catch (failure) {
                          setError(errorMessage(failure));
                        }
                      }}
                    >
                      {action === "retry" ? "Retry" : "Give up"}
                    </Button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Panel>
  );
}

function Health() {
  const [tables, setTables] = useState<Awaited<ReturnType<typeof consoleApi.health>>["tables"] | null>(null);
  const [log, setLog] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-6">
      {error && <Notice tone="error">{error}</Notice>}
      <Panel
        title="Activity log"
        id="log-check"
        actions={
          <Button
            size="sm"
            variant="secondary"
            onClick={async () => {
              try {
                const result = await consoleApi.verifyLog();
                setLog(result.ok ? `Intact: ${result.entries.toLocaleString("en-IN")} entries, last #${result.last_id}.` : `Broken: ${result.problem}`);
              } catch (failure) {
                setError(errorMessage(failure));
              }
            }}
          >
            Verify the chain
          </Button>
        }
      >
        <p className="text-sm">{log ?? "Recomputes every entry's hash and compares the daily anchors."}</p>
      </Panel>
      <Panel
        title="Tables"
        id="tables"
        actions={
          <Button
            size="sm"
            variant="secondary"
            onClick={async () => {
              try {
                setTables((await consoleApi.health()).tables);
              } catch (failure) {
                setError(errorMessage(failure));
              }
            }}
          >
            Load sizes
          </Button>
        }
      >
        {tables && (
          <Grid
            columns={["table", "rows", "size"]}
            rows={tables.map((t) => [t.table, t.rows.toLocaleString("en-IN"), `${(t.bytes / 1024 / 1024).toFixed(1)} MB`])}
          />
        )}
      </Panel>
    </div>
  );
}
