"use client";

import Link from "next/link";
import { useState } from "react";
import { Plus, Search } from "lucide-react";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { BankEntry, BankFilters, RoleName } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES, SOURCES, STATUS } from "@/lib/bank";
import { count, formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const PAGE = 50;
const REVIEWERS: RoleName[] = ["super_admin", "dean", "dept_admin", "project_coordinator", "committee_member"];

export type BankArea = "staff" | "student";

export function bankBase(area: BankArea) {
  return area === "staff" ? "/staff/bank/" : "/bank/";
}

type View = "all" | "review" | "mine";

/**
 * The Project Bank list (Phase 2 step 2): a table on wide screens, cards on phones. The server returns only what the
 * signed-in person may see; the views narrow it to their review queue or their own entries.
 */
export function BankList({ area }: { area: BankArea }) {
  const me = useMe();
  const reviewer = me.person.roles.some((role) => REVIEWERS.includes(role.role));
  const views: { key: View; label: string }[] =
    area === "student"
      ? [
          { key: "mine", label: "Your proposals" },
          { key: "all", label: "Catalogue" },
        ]
      : [
          { key: "all", label: "All entries" },
          ...(reviewer ? [{ key: "review" as const, label: "Waiting for your review" }] : []),
          { key: "mine", label: "Yours" },
        ];
  const [view, setView] = useState<View>(views[0].key);
  const [typed, setTyped] = useState("");
  const [filters, setFilters] = useState({ q: "", programme: "", status: "", source: "" });
  const [page, setPage] = useState(0);

  const request: BankFilters = {
    q: filters.q || undefined,
    programme: filters.programme || undefined,
    status: area === "student" && view === "all" ? "approved" : filters.status || undefined,
    source: filters.source || undefined,
    mine: view === "mine",
    to_review: view === "review",
    limit: PAGE,
    offset: page * PAGE,
  };
  const entries = useQuery(JSON.stringify({ view, request }), () => api.bank(request));

  function change(next: Partial<typeof filters>) {
    setFilters((current) => ({ ...current, ...next }));
    setPage(0);
  }

  const base = bankBase(area);
  const total = entries.data?.total ?? 0;
  const filtered = Boolean(filters.q || filters.programme || filters.status || filters.source);
  return (
    <>
      <PageHeader
        eyebrow="Project Bank"
        title={area === "student" ? "Project ideas" : "Project Bank"}
        description={
          area === "student"
            ? "Propose your own topic, and see the approved ideas your department offers when it opens them to teams."
            : "Project ideas from faculty, industry, TBI, CRPC, alumni and students. Every approved title is checked against earlier ones."
        }
        actions={
          <ButtonLink href={`${base}edit/`} variant="primary">
            <Plus aria-hidden="true" className="size-4" />
            {area === "student" ? "Propose a topic" : "New entry"}
          </ButtonLink>
        }
      />

      <div role="group" aria-label="Which entries" className="mb-5 flex flex-wrap gap-2">
        {views.map(({ key, label }) => (
          <button
            key={key}
            type="button"
            aria-pressed={view === key}
            onClick={() => {
              setView(key);
              setPage(0);
            }}
            className={`min-h-11 rounded-full px-5 text-sm font-semibold transition ${
              view === key ? "bg-navy-900 text-white" : "bg-white text-navy-900 ring-1 ring-line hover:ring-navy-900/30"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <form
        role="search"
        className="mb-6 grid items-end gap-3 rounded-3xl bg-white p-4 ring-1 ring-line sm:p-5 md:grid-cols-[1fr_auto_auto_auto_auto]"
        onSubmit={(event) => {
          event.preventDefault();
          change({ q: typed.trim() });
        }}
      >
        <Field id="bank-q" label="Title, code or domain">
          <div className="relative">
            <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <Input id="bank-q" type="search" value={typed} onChange={(event) => setTyped(event.target.value)} className="pl-10" />
          </div>
        </Field>
        <Field id="bank-programme" label="Programme">
          <Select id="bank-programme" value={filters.programme} onChange={(event) => change({ programme: event.target.value })}>
            <option value="">Both</option>
            <option value="major">Major</option>
            <option value="mini">Mini</option>
          </Select>
        </Field>
        {area === "staff" || view === "mine" ? (
          <Field id="bank-status" label="Status">
            <Select id="bank-status" value={filters.status} onChange={(event) => change({ status: event.target.value })}>
              <option value="">Any</option>
              {Object.entries(STATUS).map(([key, { label }]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
        ) : (
          <span className="hidden md:block" />
        )}
        {area === "staff" ? (
          <Field id="bank-source" label="Source">
            <Select id="bank-source" value={filters.source} onChange={(event) => change({ source: event.target.value })}>
              <option value="">Any</option>
              {Object.entries(SOURCES).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
        ) : (
          <span className="hidden md:block" />
        )}
        <Button type="submit" variant="dark">
          Search
        </Button>
      </form>

      <div aria-live="polite">
        {entries.error && (
          <Notice tone="error" action={<Button size="sm" variant="secondary" onClick={entries.reload}>Try again</Button>}>
            {entries.error}
          </Notice>
        )}
        {entries.loading && !entries.data && <Loading />}
        {entries.data && (
          <>
            <p className="mb-3 text-sm font-semibold text-muted">{count(total, "entry", "entries")}</p>
            {entries.data.items.length === 0 ? (
              <EmptyState title={filtered ? "Nothing matches" : emptyTitle(area, view)} action={filtered ? undefined : emptyAction(area, view, base)}>
                {filtered ? "Try fewer words, or clear the filters." : emptyText(area, view)}
              </EmptyState>
            ) : (
              <Entries entries={entries.data.items} base={base} />
            )}
            {total > PAGE && (
              <nav aria-label="Pages" className="mt-5 flex flex-wrap items-center gap-3 text-sm">
                <Button size="sm" variant="secondary" disabled={page === 0} onClick={() => setPage((n) => n - 1)}>
                  Previous
                </Button>
                <span className="tabular text-muted">
                  {page * PAGE + 1}–{Math.min(total, (page + 1) * PAGE)} of {total.toLocaleString("en-IN")}
                </span>
                <Button size="sm" variant="secondary" disabled={(page + 1) * PAGE >= total} onClick={() => setPage((n) => n + 1)}>
                  Next
                </Button>
              </nav>
            )}
          </>
        )}
      </div>
    </>
  );
}

function emptyTitle(area: BankArea, view: View) {
  if (view === "review") return "Nothing is waiting for your review";
  if (view === "mine") return area === "student" ? "You haven't proposed a topic" : "You haven't added an entry";
  return area === "student" ? "No ideas open to teams yet" : "The bank is empty";
}

function emptyText(area: BankArea, view: View) {
  if (view === "review") return "Entries that proposers send for review appear here.";
  if (view === "mine") return "Drafts stay private until you send them for review.";
  return area === "student"
    ? "Your department opens its approved ideas to teams before allocation. Check back then."
    : "Add the first idea, or import a list from Excel.";
}

function emptyAction(area: BankArea, view: View, base: string) {
  if (view === "review" || (area === "student" && view === "all")) return undefined;
  return (
    <ButtonLink href={`${base}edit/`} variant="primary" size="sm">
      {area === "student" ? "Propose a topic" : "New entry"}
    </ButtonLink>
  );
}

export function StatusPill({ status }: { status: BankEntry["status"] }) {
  return <Pill tone={STATUS[status].tone}>{STATUS[status].label}</Pill>;
}

function Entries({ entries, base }: { entries: BankEntry[]; base: string }) {
  return (
    <>
      <div className="hidden md:block">
        <TableFrame label="Project Bank entries" minWidth="min-w-[760px]">
          <thead>
            <tr>
              <th scope="col" className={thClass}>Title</th>
              <th scope="col" className={thClass}>Code</th>
              <th scope="col" className={thClass}>Source</th>
              <th scope="col" className={thClass}>Status</th>
              <th scope="col" className={thClass}>Changed</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((entry) => (
              <tr key={entry.id} className="hover:bg-surface/60">
                <td className={`${tdClass} max-w-md`}>
                  <Link href={`${base}entry/?id=${entry.id}`} className="font-semibold text-navy-900 underline-offset-4 hover:text-brand-600 hover:underline">
                    {entry.title}
                  </Link>
                  <span className="mt-0.5 block text-xs text-muted">
                    {[PROGRAMMES[entry.programme], entry.domain, entry.proposed_by && `by ${entry.proposed_by}`].filter(Boolean).join(" · ")}
                  </span>
                </td>
                <td className={`${tdClass} tabular whitespace-nowrap text-muted`}>{entry.code}</td>
                <td className={tdClass}>{SOURCES[entry.source] ?? entry.source}</td>
                <td className={tdClass}>
                  <StatusPill status={entry.status} />
                </td>
                <td className={`${tdClass} whitespace-nowrap text-muted`}>{formatDateTime(entry.updated_at)}</td>
              </tr>
            ))}
          </tbody>
        </TableFrame>
      </div>
      <ul className="space-y-3 md:hidden">
        {entries.map((entry) => (
          <li key={entry.id}>
            <Link href={`${base}entry/?id=${entry.id}`} className="block rounded-2xl bg-white p-4 ring-1 ring-line">
              <span className="flex items-start justify-between gap-3">
                <span className="font-semibold text-navy-900">{entry.title}</span>
                <StatusPill status={entry.status} />
              </span>
              <span className="mt-1 block text-sm text-muted">{[entry.code, PROGRAMMES[entry.programme], entry.domain].filter(Boolean).join(" · ")}</span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
