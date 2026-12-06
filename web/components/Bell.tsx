"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Bell as BellIcon } from "lucide-react";
import { api } from "@/lib/api/client";

const EVERY_MS = 60_000;

/** The bell with the unread count (Phase 2 step 8). Asks again every minute and on every page change. */
export function Bell({ href, light = false }: { href: string; light?: boolean }) {
  const pathname = usePathname();
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    let stopped = false;
    const ask = () =>
      api.unreadNotifications().then(
        (result) => !stopped && setUnread(result.unread),
        () => undefined,
      );
    void ask();
    const timer = setInterval(ask, EVERY_MS);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [pathname]);
  const label = unread ? `Notifications, ${unread} unread` : "Notifications";
  return (
    <Link
      href={href}
      aria-label={label}
      className={`relative inline-flex size-11 shrink-0 items-center justify-center rounded-full transition ${light ? "text-white hover:bg-white/10" : "text-navy-900 hover:bg-surface"}`}
    >
      <BellIcon aria-hidden="true" className="size-5" />
      {unread > 0 && (
        <span aria-hidden="true" className="absolute right-1 top-1 min-w-5 rounded-full bg-brand-600 px-1.5 text-center text-[11px] font-bold leading-5 text-white">
          {unread > 99 ? "99+" : unread}
        </span>
      )}
    </Link>
  );
}
