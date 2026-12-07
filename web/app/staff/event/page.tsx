"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { EventView } from "@/components/events/EventView";
import { SignedIn } from "@/components/SignedIn";
import { Loading } from "@/components/ui/Notice";

/** One event, for staff (docs/plan/06). The id comes from the query string: a static export has no dynamic routes. */
export default function Page() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <View />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function View() {
  return <EventView id={useSearchParams().get("id")} area="staff" back={{ href: "/staff/events/", label: "Back to events" }} />;
}
