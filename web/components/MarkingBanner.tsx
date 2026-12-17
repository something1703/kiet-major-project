"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ClipboardCheck, Clock } from "lucide-react";
import { api } from "@/lib/api/client";
import { formatDateTime, groupRange } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/**
 * On every staff page, for a judge whose panel is marking now: which panel and room, how many teams they have submitted,
 * and their own deadline (orange in the last 15 minutes). Checked again every minute, so it appears when the phase
 * opens and goes when it closes. A guide whose teams can be marked sees how many they have submitted. Staff with
 * nothing to mark see nothing.
 */
export function MarkingBanner() {
  const pathname = usePathname();
  const panels = useQuery("marking-banner", api.judgePanels);
  const guide = useQuery("marking-banner-guide", api.guideTeams);
  const { reload } = panels;
  const reloadGuide = guide.reload;
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const first = setTimeout(tick, 0);
    const timer = setInterval(() => {
      tick();
      reload();
      reloadGuide();
    }, 60_000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [reload, reloadGuide]);

  const open = (panels.data ?? []).filter((panel) => panel.state === "open");
  const guiding = guide.data ?? [];
  if (open.length === 0 && guiding.length === 0) return null;
  const onJudgePage = pathname.startsWith("/staff/judge") || pathname.startsWith("/staff/score");

  return (
    // Stays in view while scrolling only on screens tall enough to spare the room (not a phone turned sideways).
    <div role="status" className="relative z-20 border-b border-brand-700 bg-brand-600 text-white shadow-sm [@media(min-height:640px)]:sticky [@media(min-height:640px)]:top-14 lg:[@media(min-height:640px)]:top-0">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-1.5 px-4 py-2 sm:px-6 lg:px-10">
        <span className="inline-flex shrink-0 items-center gap-2 text-sm font-bold">
          <span aria-hidden="true" className="relative flex size-2.5">
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-white opacity-75" />
            <span className="relative inline-flex size-2.5 rounded-full bg-white" />
          </span>
          Marking is open
        </span>
        <ul className="order-last flex basis-full flex-wrap gap-x-4 gap-y-1 text-sm sm:order-none sm:basis-auto sm:flex-1">
          {open.map((panel) => {
            const done = panel.teams.filter((team) => team.submitted).length;
            const left = panel.marks_until && now !== null ? new Date(panel.marks_until).getTime() - now : null;
            const soon = left !== null && left <= 15 * 60_000;
            return (
              <li key={panel.panel_id} className="min-w-0">
                <span className="font-semibold">{panel.panel}</span>
                {groupRange(panel.teams.map((team) => team.code)) && <span className="font-semibold"> · {groupRange(panel.teams.map((team) => team.code))}</span>}
                {panel.room && <span className="text-white/85"> · {panel.room}</span>}
                <span className="text-white/85">{` · ${done} of ${panel.teams.length} submitted`}</span>
                {panel.marks_until && (
                  <span className={`ml-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-bold ${soon ? "bg-white text-critical" : "bg-white/20"}`}>
                    <Clock aria-hidden="true" className="size-3" />
                    {left !== null && left <= 0
                      ? "Marking time is over"
                      : soon && left !== null
                        ? `${Math.max(1, Math.round(left / 60_000))} min left`
                        : `Until ${formatDateTime(panel.marks_until)}`}
                  </span>
                )}
              </li>
            );
          })}
          {guiding.length > 0 && (
            <li className="min-w-0">
              <span className="font-semibold">Guide marks</span>
              <span className="text-white/85">{` · ${guiding.filter((team) => team.submitted || team.given_for_you?.length).length} of ${guiding.length} of your teams done`}</span>
            </li>
          )}
        </ul>
        {!onJudgePage && (
          <Link
            href="/staff/judge/"
            className="ml-auto inline-flex min-h-10 shrink-0 items-center gap-2 rounded-full bg-white px-4 text-sm font-bold text-brand-700 transition hover:bg-brand-50"
          >
            <ClipboardCheck aria-hidden="true" className="size-4" />
            Mark your teams
          </Link>
        )}
      </div>
    </div>
  );
}
