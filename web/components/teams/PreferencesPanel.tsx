"use client";

import { useState } from "react";
import { ArrowDown, ArrowUp, X } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { Preferences, TeamDetail } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/** A team ranks approved ideas while the department takes preferences (Phase 2 step 5). Allocation stays the department's. */
export function PreferencesPanel({ team }: { team: TeamDetail }) {
  const prefs = useQuery(`prefs-${team.id}`, () => api.preferences(team.id));
  if (!prefs.data || !prefs.data.open) return prefs.loading ? null : prefs.error ? <Notice tone="error">{prefs.error}</Notice> : null;
  return <Ranking key={prefs.data.saved_at ?? "new"} team={team} prefs={prefs.data} onSaved={prefs.setData} />;
}

function Ranking({ team, prefs, onSaved }: { team: TeamDetail; prefs: Preferences; onSaved: (prefs: Preferences) => void }) {
  const catalogue = useQuery(`catalogue-${team.programme}`, () => api.bank({ programme: team.programme, status: "approved", limit: 100 }));
  const [chosen, setChosen] = useState(prefs.entries.map((entry) => ({ id: entry.id, code: entry.code, title: entry.title })));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const move = (index: number, by: number) =>
    setChosen((current) => {
      const next = [...current];
      [next[index], next[index + by]] = [next[index + by], next[index]];
      return next;
    });

  async function save() {
    setPending(true);
    setError(null);
    try {
      onSaved(await api.setPreferences(team.id, chosen.map((entry) => entry.id)));
      setDone("Saved. Your department allocates projects using every team's ranking.");
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <Panel
      title="Your preferences"
      id="preferences"
      description={`Rank up to ${prefs.max} ideas from your department's bank, best first. Teams that rank earlier are considered first; the department decides.`}
    >
      <div className="space-y-4">
        {chosen.length > 0 && (
          <ol className="space-y-2">
            {chosen.map((entry, index) => (
              <li key={entry.id} className="flex items-center gap-3 rounded-2xl bg-surface p-3 ring-1 ring-line">
                <span className="font-display text-lg font-bold text-brand-600">{index + 1}</span>
                <span className="min-w-0 flex-1 text-sm">
                  <span className="block font-semibold text-ink">{entry.title}</span>
                  <span className="text-muted">{entry.code}</span>
                </span>
                {prefs.can_edit && (
                  <span className="flex">
                    <Button size="sm" variant="ghost" aria-label={`Move ${entry.code} up`} disabled={index === 0} onClick={() => move(index, -1)}>
                      <ArrowUp aria-hidden="true" className="size-4" />
                    </Button>
                    <Button size="sm" variant="ghost" aria-label={`Move ${entry.code} down`} disabled={index === chosen.length - 1} onClick={() => move(index, 1)}>
                      <ArrowDown aria-hidden="true" className="size-4" />
                    </Button>
                    <Button size="sm" variant="ghost" aria-label={`Remove ${entry.code}`} onClick={() => setChosen((current) => current.filter((item) => item.id !== entry.id))}>
                      <X aria-hidden="true" className="size-4" />
                    </Button>
                  </span>
                )}
              </li>
            ))}
          </ol>
        )}
        {prefs.can_edit && chosen.length < prefs.max && (
          <details className="rounded-2xl bg-white ring-1 ring-line">
            <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-navy-900">Add an idea</summary>
            {catalogue.loading && <Loading />}
            <ul className="divide-y divide-line">
              {catalogue.data?.items
                .filter((entry) => entry.department_id === team.department_id && !chosen.some((item) => item.id === entry.id))
                .map((entry) => (
                  <li key={entry.id}>
                    <button
                      type="button"
                      onClick={() => setChosen((current) => [...current, { id: entry.id, code: entry.code, title: entry.title }])}
                      className="flex min-h-11 w-full flex-col px-4 py-2 text-left text-sm hover:bg-surface"
                    >
                      <span className="font-semibold text-ink">{entry.title}</span>
                      <span className="text-muted">
                        {entry.code} · {entry.domain}
                      </span>
                    </button>
                  </li>
                ))}
            </ul>
          </details>
        )}
        {prefs.saved_at && <p className="text-xs text-muted">Last saved {formatDateTime(prefs.saved_at)}.</p>}
        <div aria-live="polite">{done && <Notice tone="success">{done}</Notice>}</div>
        {error && <Notice tone="error">{error}</Notice>}
        {prefs.can_edit && (
          <Button pending={pending} onClick={() => void save()}>
            Save ranking
          </Button>
        )}
      </div>
    </Panel>
  );
}
