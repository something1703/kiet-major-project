"use client";

import { AppShell } from "@/components/AppShell";
import { FeedbackForm } from "@/components/FeedbackForm";
import { SignedIn } from "@/components/SignedIn";
import { PageHeader } from "@/components/ui/Page";

/** Feedback from students (Phase 5 step 2). */
export default function FeedbackPage() {
  return (
    <SignedIn area="student">
      <AppShell>
        <PageHeader eyebrow="Your projects" title="Feedback" />
        <FeedbackForm defaultRole="student" />
      </AppShell>
    </SignedIn>
  );
}
