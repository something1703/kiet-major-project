"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { CheckCheck } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { NotificationItem } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import { RichText } from "@/lib/rich-text";

const PAGE = 30;

/** Everything the portal told this person, newest first; opening one marks it read and goes where it points. */
export function NotificationList() {
  const router = useRouter();
  const [page, setPage] = useState(0);
  const [onlyUnread, setOnlyUnread] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const list = useQuery(`notifications-${page}-${onlyUnread}`, () => api.notifications({ unread_only: onlyUnread, limit: PAGE, offset: page * PAGE }));

  async function open(item: NotificationItem) {
    setError(null);
    try {
      if (!item.read_at) await api.readNotification(item.id);
      if (item.link) router.push(item.link);
      else list.reload();
    } catch (failure) {
      setError(errorMessage(failure));
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Updates"
        title="Notifications"
        description="What happened to your projects and what needs you. They are also sent to your KIET email."
        actions={
          list.data && list.data.unread > 0 ? (
            <Button
              variant="secondary"
              onClick={async () => {
                await api.readAllNotifications().catch((failure) => setError(errorMessage(failure)));
                list.reload();
              }}
            >
              <CheckCheck aria-hidden="true" className="size-4" /> Mark all as read
            </Button>
          ) : undefined
        }
      />
      <div role="group" aria-label="Which notifications" className="mb-5 flex gap-2">
        {[
          { key: false, label: "All" },
          { key: true, label: "Unread" },
        ].map(({ key, label }) => (
          <button
            key={label}
            type="button"
            aria-pressed={onlyUnread === key}
            onClick={() => {
              setOnlyUnread(key);
              setPage(0);
            }}
            className={`min-h-11 rounded-full px-5 text-sm font-semibold ${onlyUnread === key ? "bg-navy-900 text-white" : "bg-white text-navy-900 ring-1 ring-line"}`}
          >
            {label}
          </button>
        ))}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {list.error && <Notice tone="error">{list.error}</Notice>}
      {list.loading && !list.data && <Loading />}
      {list.data &&
        (list.data.items.length === 0 ? (
          <EmptyState title={onlyUnread ? "Nothing unread" : "No notifications yet"}>When something happens to your projects, it appears here.</EmptyState>
        ) : (
          <ul className="divide-y divide-line overflow-hidden rounded-3xl bg-white ring-1 ring-line">
            {list.data.items.map((item) => (
              <li key={item.id}>
                <button type="button" onClick={() => void open(item)} className="flex w-full items-start gap-3 px-5 py-4 text-left transition hover:bg-surface">
                  <span aria-hidden="true" className={`mt-2 size-2 shrink-0 rounded-full ${item.read_at ? "bg-transparent" : "bg-brand-600"}`} />
                  <span className="min-w-0 flex-1">
                    <span className={`block ${item.read_at ? "text-ink" : "font-semibold text-navy-900"}`}>
                      {item.title}
                      {!item.read_at && <span className="sr-only"> (unread)</span>}
                    </span>
                    {item.body &&
                      (item.kind === "message" ? (
                        <RichText text={item.body} links={false} className="mt-0.5 text-sm text-muted" />
                      ) : (
                        <span className="mt-0.5 block whitespace-pre-line text-sm text-muted">{item.body}</span>
                      ))}
                    <span className="mt-1 block text-xs text-muted">{formatDateTime(item.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        ))}
      {list.data && list.data.total > PAGE && (
        <nav aria-label="Pages" className="mt-5 flex items-center gap-3 text-sm">
          <Button size="sm" variant="secondary" disabled={page === 0} onClick={() => setPage((n) => n - 1)}>
            Newer
          </Button>
          <Button size="sm" variant="secondary" disabled={(page + 1) * PAGE >= list.data.total} onClick={() => setPage((n) => n + 1)}>
            Older
          </Button>
        </nav>
      )}
    </>
  );
}
