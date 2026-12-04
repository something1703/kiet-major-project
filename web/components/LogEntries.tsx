"use client";

import { ChevronDown } from "lucide-react";
import type { LogEntry } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { actionLabel, showValue } from "@/lib/log-words";
import { Pill } from "./ui/Page";

/** Before and after of a change (ui-ux §3 DiffView): only the fields that changed are stored, so all are shown. */
export function DiffView({ before, after }: { before: Record<string, unknown> | null; after: Record<string, unknown> | null }) {
  const keys = Array.from(new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})]));
  if (keys.length === 0) return null;
  return (
    <table className="mt-2 w-full text-left text-sm">
      <thead>
        <tr className="text-[11px] uppercase tracking-wider text-muted">
          <th scope="col" className="py-1 pr-3 font-semibold">Field</th>
          {before && <th scope="col" className="py-1 pr-3 font-semibold">Before</th>}
          {after && <th scope="col" className="py-1 font-semibold">{before ? "After" : "Value"}</th>}
        </tr>
      </thead>
      <tbody>
        {keys.map((key) => (
          <tr key={key} className="align-top">
            <th scope="row" className="py-1 pr-3 font-normal text-muted">{key.replaceAll("_", " ")}</th>
            {before && <td className="py-1 pr-3 break-all text-muted line-through decoration-red-300">{showValue(before[key])}</td>}
            {after && <td className="py-1 break-all font-medium text-ink">{showValue(after[key])}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function tone(action: string) {
  if (action === "denied" || action === "auth.refused") return "red" as const;
  if (action.startsWith("roles.")) return "navy" as const;
  if (action.startsWith("import.")) return "orange" as const;
  if (action === "contact_viewed") return "sky" as const;
  return "slate" as const;
}

/** A list of activity-log entries, newest first, each expandable to its details. */
export function LogEntries({ entries }: { entries: LogEntry[] }) {
  return (
    <ol className="divide-y divide-line overflow-hidden rounded-2xl bg-white ring-1 ring-line">
      {entries.map((entry) => {
        const details = entry.before || entry.after || entry.reason || entry.ip;
        const summary = (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <Pill tone={tone(entry.action)}>{actionLabel(entry.action)}</Pill>
            <span className="text-sm font-semibold text-ink">{entry.actor_label}</span>
            {entry.actor_role && <span className="text-xs text-muted">{entry.actor_role.replaceAll("_", " ")}</span>}
            <time dateTime={entry.at} className="ml-auto text-xs tabular text-muted">
              {formatDateTime(entry.at)}
            </time>
            {details && <ChevronDown aria-hidden="true" className="size-4 text-muted transition group-open:rotate-180" />}
          </div>
        );
        return (
          <li key={entry.id} className="px-4 py-3 text-sm sm:px-5">
            {details ? (
              <details className="group">
                <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">{summary}</summary>
                <div className="mt-3 rounded-xl bg-surface px-4 py-3">
                  {entry.reason && (
                    <p>
                      <span className="font-semibold text-navy-900">Reason:</span> {entry.reason}
                    </p>
                  )}
                  <DiffView before={entry.before} after={entry.after} />
                  <p className="mt-2 text-xs text-muted">
                    Entry {entry.id} · {entry.entity_type}
                    {entry.entity_id ? ` ${entry.entity_id}` : ""}
                    {entry.ip ? ` · from ${entry.ip}` : ""}
                  </p>
                </div>
              </details>
            ) : (
              summary
            )}
          </li>
        );
      })}
    </ol>
  );
}
