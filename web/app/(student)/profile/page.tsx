"use client";

import { AppShell } from "@/components/AppShell";
import { Profile } from "@/components/Profile";
import { SignedIn } from "@/components/SignedIn";

export default function StudentProfilePage() {
  return (
    <SignedIn area="student">
      <AppShell>
        <Profile />
      </AppShell>
    </SignedIn>
  );
}
