"use client";

import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Pill } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import { CHANGE_KIND, CHANGE_STATUS } from "@/lib/teams";
import { useQuery } from "@/lib/use-query";

/** Change requests waiting for the reader (Phase 2 step 7): their step to decide, or approved ones to apply. */
export default function ChangeRequestsPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Waiting />
      </AppShell>
    </SignedIn>
  );
}

function Waiting() {
  const waiting = useQuery("change-requests-waiting", api.waitingChanges);
  return (
    <>
      <PageHeader
        eyebrow="Decisions"
        title="Change requests"
        description="Requests whose current step is yours, and approved ones you can apply. Open the team to read the request and decide."
      />
      {waiting.error && <Notice tone="error">{waiting.error}</Notice>}
      {waiting.loading && !waiting.data && <Loading />}
      {waiting.data &&
        (waiting.data.length === 0 ? (
          <EmptyState title="Nothing is waiting for you">When a team asks for a change and it is your step, it appears here and in your notifications.</EmptyState>
        ) : (
          <ul className="space-y-3">
            {waiting.data.map((request) => (
              <li key={request.id}>
                <Link href={`/staff/team/?id=${request.team_id}#changes`} className="block rounded-3xl bg-white p-5 ring-1 ring-line transition hover:ring-navy-900/30">
                  <span className="flex flex-wrap items-center justify-between gap-3">
                    <span className="font-semibold text-navy-900">
                      {request.team_code} · {CHANGE_KIND[request.kind]}
                    </span>
                    <Pill tone={CHANGE_STATUS[request.status].tone}>{request.can_apply ? "To apply" : `Your step: ${request.steps.find((step) => step.current)?.role ?? ""}`}</Pill>
                  </span>
                  <span className="mt-1 line-clamp-2 block text-sm text-ink">{request.reason}</span>
                  <span className="mt-1 block text-xs text-muted">
                    Asked by {request.requested_by}, {formatDateTime(request.created_at)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ))}
    </>
  );
}
