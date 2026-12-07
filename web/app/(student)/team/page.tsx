"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { TeamRequests } from "@/components/teams/TeamRequests";
import { TeamView } from "@/components/teams/TeamView";
import { Loading } from "@/components/ui/Notice";

/** "My team" (Phase 2 step 6; forming a team, docs/plan/07): the project, members and mentor with their contacts. The id comes from the query string: a static export has no dynamic routes. */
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

/** Without a team id, a student forms their team here (docs/plan/07 §3). */
function View() {
  const id = useSearchParams().get("id");
  return id ? <TeamView area="student" id={id} /> : <TeamRequests />;
}
