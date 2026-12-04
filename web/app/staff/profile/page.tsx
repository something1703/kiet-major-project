"use client";

import { AppShell } from "@/components/AppShell";
import { Profile } from "@/components/Profile";
import { SignedIn } from "@/components/SignedIn";

export default function StaffProfilePage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Profile />
      </AppShell>
    </SignedIn>
  );
}
