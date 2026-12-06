"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { TeamView } from "@/components/teams/TeamView";
import { Loading } from "@/components/ui/Notice";

/** A team, for staff (Phase 2 step 6). The id comes from the query string: a static export has no dynamic routes. */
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
  return <TeamView area="staff" id={useSearchParams().get("id")} />;
}
