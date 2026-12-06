"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { TeamView } from "@/components/teams/TeamView";
import { Loading } from "@/components/ui/Notice";

/** "My team" (Phase 2 step 6): the project, members and mentor with their contacts. The id comes from the query string: a static export has no dynamic routes. */
export default function Page() {
  return (
    <SignedIn area="student">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <View />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function View() {
  return <TeamView area="student" id={useSearchParams().get("id")} />;
}
