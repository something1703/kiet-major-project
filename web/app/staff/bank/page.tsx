"use client";

import { AppShell } from "@/components/AppShell";
import { BankList } from "@/components/bank/BankList";
import { SignedIn } from "@/components/SignedIn";

/** The Project Bank list (Phase 2 step 2). */
export default function BankPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <BankList area="staff" />
      </AppShell>
    </SignedIn>
  );
}
