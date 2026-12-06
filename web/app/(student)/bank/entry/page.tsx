"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { BankEntryView } from "@/components/bank/BankEntryView";
import { SignedIn } from "@/components/SignedIn";
import { Loading } from "@/components/ui/Notice";

/** One Project Bank entry. The id comes from the query string: a static export has no dynamic routes. */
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
  return <BankEntryView area="student" id={useSearchParams().get("id")} />;
}
