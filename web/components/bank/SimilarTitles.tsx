import type { SimilarTitle } from "@/lib/api/types";
import { alike, STATUS } from "@/lib/bank";

/** Earlier titles that look like this one (§15.2 "no repeats"), most alike first; with `limit`, the closest few. */
export function SimilarTitles({ matches, limit }: { matches: SimilarTitle[]; limit?: number }) {
  const shown = limit ? matches.slice(0, limit) : matches;
  const more = matches.length - shown.length;
  return (
    <ul className="divide-y divide-amber-200/70 rounded-2xl bg-white/70 ring-1 ring-amber-200">
      {shown.map((match) => (
        <li key={match.ref} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-3">
          <span className="min-w-0">
            <span className="block font-semibold text-ink">{match.title}</span>
            <span className="text-xs text-muted">
              {match.code} · {match.department} · {match.status === "team" ? "Earlier team" : STATUS[match.status].label}
            </span>
          </span>
          <span className="tabular text-sm font-semibold text-amber-900">{alike(match.score)}</span>
        </li>
      ))}
      {more > 0 && <li className="px-4 py-3 text-sm text-amber-900">and {more} more, less alike</li>}
    </ul>
  );
}
