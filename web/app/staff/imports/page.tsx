"use client";

import { useRef, useState } from "react";
import { Download, FileSpreadsheet, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { ImportBatch, ImportKind } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { count, formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/** Imports (Phase 1 step 7, ui-ux ImportWizard): upload → preview with row problems → save → undo. */
export default function ImportsPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Imports />
      </AppShell>
    </SignedIn>
  );
}

const ORDER: ImportKind["name"][] = ["students", "faculty", "sections", "roles", "teams", "bank", "departments"];

function Imports() {
  const me = useMe();
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
  const kinds = useQuery("import-kinds", api.importKinds);
  const recent = useQuery("imports", api.imports);
  const [chosen, setChosen] = useState<ImportKind["name"]>("students");
  // Bumped after an undo, so the panel above never keeps showing an import as saved once it is undone.
  const [round, setRound] = useState(0);

  const available = (kinds.data ?? [])
    .filter((kind) => superAdmin || kind.name !== "departments")
    .sort((a, b) => ORDER.indexOf(a.name) - ORDER.indexOf(b.name));
  // A coordinator may import only Project Bank lists: the first kind they may use is chosen until they pick one.
  const kind = available.find((item) => item.name === chosen) ?? available[0];

  return (
    <>
      <PageHeader
        eyebrow="Data"
        title="Imports"
        description={`Bring in ${available.length && available.every((item) => item.name === "bank") ? "Project Bank lists" : `${superAdmin ? "departments, sections" : "sections"}, staff, students, roles and Project Bank lists`} from Excel. You see every change and every problem before anything is saved.`}
      />

      {kinds.error && (
        <div className="mt-6">
          <Notice tone="error" action={<Button size="sm" variant="secondary" onClick={kinds.reload}>Try again</Button>}>
            {kinds.error}
          </Notice>
        </div>
      )}
      {kinds.loading && !kinds.data && <Loading />}

      {kind && (
        <>
          <fieldset className="mt-6">
            <legend className="font-display text-lg font-bold text-navy-900">What are you importing?</legend>
            <div className="mt-3 flex flex-wrap gap-2">
              {available.map((item) => (
                <label
                  key={item.name}
                  className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-full px-5 text-sm font-semibold ring-1 transition has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand-500 ${item.name === kind?.name ? "bg-navy-900 text-white ring-navy-900" : "bg-white text-navy-900 ring-line hover:ring-navy-900/30"}`}
                >
                  <input type="radio" name="kind" value={item.name} checked={item.name === kind?.name} onChange={() => setChosen(item.name)} className="sr-only" />
                  {item.title}
                </label>
              ))}
            </div>
          </fieldset>
          <Wizard key={`${kind.name}-${round}`} kind={kind} onChanged={recent.reload} />
        </>
      )}

      <h2 className="mb-3 mt-12 font-display text-lg font-bold text-navy-900">Recent imports</h2>
      <RecentImports
        batches={recent.data}
        loading={recent.loading}
        error={recent.error}
        onChanged={recent.reload}
        onUndone={() => setRound((n) => n + 1)}
      />
    </>
  );
}

function Wizard({ kind, onChanged }: { kind: ImportKind; onChanged: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [batch, setBatch] = useState<ImportBatch | null>(null);
  const [pending, setPending] = useState<"template" | "preview" | "commit" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run<T>(what: typeof pending, action: () => Promise<T>): Promise<T | undefined> {
    setPending(what);
    setError(null);
    try {
      return await action();
    } catch (failure) {
      setError(errorMessage(failure));
      return undefined;
    } finally {
      setPending(null);
    }
  }

  async function check() {
    if (!file) return;
    const result = await run("preview", () => api.importPreview(kind.name, file));
    if (result) {
      setBatch(result);
      onChanged();
    }
  }

  async function save() {
    if (!batch) return;
    const result = await run("commit", () => api.importCommit(batch.id));
    if (result) {
      setBatch(result);
      onChanged();
    }
  }

  function restart() {
    setBatch(null);
    setFile(null);
    setError(null);
    if (input.current) input.current.value = "";
  }

  const headers = Object.fromEntries(kind.columns.map((column) => [column.key, column.header]));
  return (
    <section aria-label={`${kind.title} import`} className="mt-6 space-y-8 rounded-3xl bg-white p-5 ring-1 ring-line sm:p-8">
      <div>
        <h2 className="font-display text-lg font-bold text-navy-900">1. Fill in the template</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink">
          {kind.instructions.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer font-semibold text-brand-600">The columns ({kind.columns.length})</summary>
          <dl className="mt-2 grid gap-x-4 gap-y-2 sm:grid-cols-[12rem_1fr]">
            {kind.columns.map((column) => (
              <div key={column.key} className="contents">
                <dt className="font-medium text-ink">
                  {column.header}
                  {!column.required && <span className="font-normal text-muted"> (optional)</span>}
                </dt>
                <dd className="text-muted">
                  {column.help} <span className="text-ink">e.g. {column.example}</span>
                </dd>
              </div>
            ))}
          </dl>
        </details>
        <Button variant="secondary" className="mt-4" pending={pending === "template"} onClick={() => run("template", () => api.importTemplate(kind.name))}>
          <Download aria-hidden="true" className="size-4" />
          Download the {kind.title.toLowerCase()} template
        </Button>
      </div>

      {!batch || batch.status === "failed" ? (
        <div>
          <h2 className="font-display text-lg font-bold text-navy-900">2. Upload it and check</h2>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <label className="flex min-h-11 cursor-pointer items-center gap-2 rounded-full border border-dashed border-navy-900/25 bg-surface px-5 text-sm font-semibold text-navy-900 hover:border-navy-900 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand-500">
              <FileSpreadsheet aria-hidden="true" className="size-4 text-navy-700" />
              <span>{file ? file.name : "Choose an Excel file (.xlsx)"}</span>
              <input
                ref={input}
                type="file"
                accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                className="sr-only"
                onChange={(event) => {
                  setFile(event.target.files?.[0] ?? null);
                  setBatch(null);
                }}
              />
            </label>
            <Button onClick={check} disabled={!file} pending={pending === "preview"}>
              <Upload aria-hidden="true" className="size-4" />
              Check the file
            </Button>
          </div>
          {batch?.status === "failed" && (
            <div className="mt-4">
              <Notice tone="error" title="This file can't be imported">
                <ul className="list-disc pl-5">
                  {batch.file_problems.map((problem) => (
                    <li key={problem}>{problem}</li>
                  ))}
                </ul>
              </Notice>
            </div>
          )}
        </div>
      ) : (
        <Preview batch={batch} headers={headers} pending={pending} onSave={save} onRestart={restart} />
      )}

      {error && <Notice tone="error">{error}</Notice>}
    </section>
  );
}

function Preview({
  batch,
  headers,
  pending,
  onSave,
  onRestart,
}: {
  batch: ImportBatch;
  headers: Record<string, string>;
  pending: string | null;
  onSave: () => void;
  onRestart: () => void;
}) {
  const { create = 0, update = 0, unchanged = 0 } = batch.counts;
  const changes = create + update;
  const saved = batch.status === "committed";
  const tiles = [
    { label: saved ? "Added" : "Will add", value: create },
    { label: saved ? "Updated" : "Will update", value: update },
    { label: "No change", value: unchanged },
    { label: "Rows with problems", value: batch.rows_error },
  ];
  return (
    <div>
      <h2 className="font-display text-lg font-bold text-navy-900">{saved ? "Saved" : "2. Check what will change"}</h2>
      <p className="mt-1 text-sm text-muted">
        {batch.file_name} · {count(batch.rows_total, "row")}
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-2xl bg-surface px-4 py-3">
            <dt className="text-sm text-muted">{tile.label}</dt>
            <dd className="tabular font-display text-3xl font-bold text-navy-900">{tile.value.toLocaleString("en-IN")}</dd>
          </div>
        ))}
      </dl>

      {batch.problems.length > 0 && (
        <div className="mt-4">
          <Notice tone="error" title={`${count(batch.rows_error, "row")} can't be imported`}>
            Fix these rows in your file and upload it again. Nothing has been saved.
            {batch.problem_count > batch.problems.length && ` The first ${batch.problems.length} of ${batch.problem_count} problems are shown.`}
          </Notice>
          <div className="mt-3 max-h-96 overflow-auto rounded-2xl ring-1 ring-line">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-surface text-[11px] uppercase tracking-wider text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 font-semibold">Row</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Column</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Problem</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {batch.problems.map((problem, index) => (
                  <tr key={index}>
                    <td className="tabular px-3 py-2">{problem.row}</td>
                    <td className="px-3 py-2">{problem.column ? (headers[problem.column] ?? problem.column) : "—"}</td>
                    <td className="px-3 py-2">{problem.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {batch.sample.some((row) => row.action !== "unchanged") && (
        <details className="mt-4 text-sm" open={!saved && batch.problems.length === 0}>
          <summary className="cursor-pointer font-semibold text-brand-600">What {saved ? "changed" : "will change"}</summary>
          <ul className="mt-2 max-h-80 divide-y divide-line overflow-auto rounded-2xl ring-1 ring-line">
            {batch.sample
              .filter((row) => row.action !== "unchanged")
              .map((row) => (
                <li key={row.row} className="px-3 py-2">
                  <span className="font-medium">{row.action === "create" ? "Add" : "Update"}</span> {row.label}
                  <span className="text-muted"> · row {row.row}</span>
                  {Object.entries(row.shown).map(([field, [before, after]]) => (
                    <div key={field} className="text-muted">
                      {field}: {before ?? "blank"} → <span className="text-ink">{after ?? "blank"}</span>
                    </div>
                  ))}
                </li>
              ))}
          </ul>
        </details>
      )}

      <div className="mt-6 flex flex-wrap gap-3">
        {!saved && (
          <Button onClick={onSave} pending={pending === "commit"} disabled={batch.problems.length > 0 || changes === 0}>
            {changes === 0 ? "Nothing to save" : `Save ${count(changes, "change")}`}
          </Button>
        )}
        <Button variant={saved ? "primary" : "ghost"} onClick={onRestart}>
          {saved ? "Import another file" : "Start again"}
        </Button>
      </div>
      {saved && (
        <div className="mt-4">
          <Notice tone="success">
            Saved {formatDateTime(batch.committed_at ?? batch.created_at)}. Made a mistake? Undo it below in Recent imports while nobody has used the new
            records yet.
          </Notice>
        </div>
      )}
    </div>
  );
}

const STATUS: Record<ImportBatch["status"], string> = {
  previewed: "Checked, not saved",
  committed: "Saved",
  undone: "Undone",
  failed: "Couldn't be read",
};

function RecentImports({
  batches,
  loading,
  error,
  onChanged,
  onUndone,
}: {
  batches: ImportBatch[] | undefined;
  loading: boolean;
  error: string | undefined;
  onChanged: () => void;
  onUndone: () => void;
}) {
  const [confirming, setConfirming] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<{ tone: "error" | "success"; text: string } | null>(null);

  async function undo(id: string) {
    setPending(true);
    setMessage(null);
    try {
      await api.importUndo(id);
      setMessage({ tone: "success", text: "The import was undone." });
      onChanged();
      onUndone();
    } catch (failure) {
      setMessage({ tone: "error", text: errorMessage(failure) });
    } finally {
      setPending(false);
      setConfirming(null);
    }
  }

  if (error) return <Notice tone="error">{error}</Notice>;
  if (loading && !batches) return <Loading />;
  if (!batches?.length) return <EmptyState title="No imports yet">Your imports will be listed here, with an Undo button while it is still possible.</EmptyState>;
  return (
    <div className="space-y-3">
      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      <ul className="divide-y divide-line overflow-hidden rounded-2xl bg-white ring-1 ring-line">
        {batches.map((batch) => (
          <li key={batch.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-4 text-sm">
            <div className="min-w-0 flex-1">
              <p className="font-semibold text-navy-900">
                {batch.kind.charAt(0).toUpperCase() + batch.kind.slice(1)} · {batch.file_name}
              </p>
              <p className="text-muted">
                {formatDateTime(batch.created_at)} · {STATUS[batch.status]}
                {batch.status === "committed" && ` · added ${batch.counts.create ?? 0}, updated ${batch.counts.update ?? 0}`}
              </p>
            </div>
            {batch.status === "committed" &&
              (confirming === batch.id ? (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-ink">Undo? Added records are removed and updated ones go back.</span>
                  <Button size="sm" variant="danger" pending={pending} onClick={() => undo(batch.id)}>
                    Undo import
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setConfirming(null)}>
                    Keep it
                  </Button>
                </div>
              ) : (
                <Button size="sm" variant="secondary" onClick={() => setConfirming(batch.id)}>
                  Undo
                </Button>
              ))}
          </li>
        ))}
      </ul>
    </div>
  );
}
