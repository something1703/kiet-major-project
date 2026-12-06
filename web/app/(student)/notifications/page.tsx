"use client";

import { AppShell } from "@/components/AppShell";
import { NotificationList } from "@/components/NotificationList";
import { SignedIn } from "@/components/SignedIn";

/** Notifications (Phase 2 step 8). */
export default function NotificationsPage() {
  return (
    <SignedIn area="student">
      <AppShell>
        <NotificationList />
      </AppShell>
    </SignedIn>
  );
}
