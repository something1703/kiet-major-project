"use client";

import Link from "next/link";
import { XCircle } from "lucide-react";
import { api } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/**
 * The red banner (Phase 3 step 6): a rejection of the student's team stays on their home and team pages until they
 * open it; then it stays under Rejections on the team page. Staff never see it.
 */
export function RejectionBanner({ teamId }: { teamId?: string }) {
  const banner = useQuery("my-rejections", api.myRejections);
  const items = (banner.data ?? []).filter((item) => !teamId || item.team_id === teamId);
  if (items.length === 0) return null;
  return (
    <ul className="mb-6 space-y-2">
      {items.map((item) => (
        <li key={item.id} role="alert" className="flex flex-wrap items-start gap-3 rounded-2xl bg-red-600 p-4 text-sm text-white shadow-lg shadow-red-600/20">
          <XCircle aria-hidden="true" className="mt-px size-5 shrink-0" />
          <div className="min-w-0 flex-1">
            <p className="font-semibold">
              {item.label} was rejected ({item.team_code})
            </p>
            <p className="mt-1 text-white/90">
              {item.rejected_by}: {item.remark}
            </p>
            <p className="mt-1 text-xs text-white/75">{formatDateTime(item.rejected_at)}</p>
          </div>
          <Link
            href={`/team/?id=${item.team_id}#rejections`}
            onClick={() => void api.seenRejection(item.id).then(banner.reload, () => undefined)}
            className="inline-flex min-h-11 items-center rounded-full bg-white px-4 font-semibold text-red-700"
          >
            Open
          </Link>
        </li>
      ))}
    </ul>
  );
}
