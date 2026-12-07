"use client";

import { CalendarClock, ClipboardList, Presentation, Upload } from "lucide-react";
import Link from "next/link";
import { Loading, Notice } from "@/components/ui/Notice";
import { Pill } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { AgendaItem } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const ICONS = { event: CalendarClock, slot: Presentation, deadline: Upload };

/** A student's "To do": events, their own presentation slots and submissions still due, soonest first (docs/plan/06). */
export function Agenda({ limit }: { limit?: number }) {
  const agenda = useQuery("agenda", () => api.agenda());
  if (agenda.error) return <Notice tone="error">{agenda.error}</Notice>;
  if (!agenda.data) return <Loading />;
  const items = limit ? agenda.data.slice(0, limit) : agenda.data;
  if (items.length === 0)
    return (
      <div className="flex items-start gap-4">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
          <ClipboardList aria-hidden="true" className="size-5" />
        </span>
        <div>
          <p className="font-semibold text-ink">Nothing to do yet</p>
          <p className="mt-1 text-sm text-muted">Presentations, reviews and submission deadlines appear here as your department sets them. You also get an email.</p>
        </div>
      </div>
    );
  return (
    <>
      <ul className="space-y-3">
        {items.map((item) => (
          <AgendaRow key={item.id} item={item} />
        ))}
      </ul>
      {limit && agenda.data.length > limit && (
        <Link href="/schedule/" className="mt-4 inline-block text-sm font-semibold text-brand-600 underline-offset-4 hover:underline">
          See all {agenda.data.length} on your schedule
        </Link>
      )}
    </>
  );
}

function AgendaRow({ item }: { item: AgendaItem }) {
  const Icon = ICONS[item.kind];
  return (
    <li>
      <Link href={item.link} className="flex items-start gap-4 rounded-2xl bg-surface p-4 ring-1 ring-line transition hover:ring-navy-900/30">
        <span className={`flex size-10 shrink-0 items-center justify-center rounded-xl ${item.kind === "deadline" ? "bg-amber-50 text-amber-800" : "bg-white text-navy-900"} ring-1 ring-line`}>
          <Icon aria-hidden="true" className="size-5" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-bold uppercase tracking-wider text-brand-600">{item.label}</span>
            {item.cancelled && <Pill tone="red">Cancelled</Pill>}
          </span>
          <span className={`mt-0.5 block font-semibold text-navy-900 ${item.cancelled ? "line-through decoration-1" : ""}`}>{item.title}</span>
          <span className="mt-0.5 block text-sm text-muted">
            {[item.when ? `${item.kind === "deadline" ? "Due " : ""}${formatDateTime(item.when)}` : "Time to be announced", item.where, item.detail].filter(Boolean).join(" · ")}
          </span>
        </span>
      </Link>
    </li>
  );
}
