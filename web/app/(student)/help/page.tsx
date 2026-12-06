"use client";

import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { HelpTopics } from "@/components/HelpTopics";
import { SignedIn } from "@/components/SignedIn";
import { PageHeader } from "@/components/ui/Page";
import { STUDENT_HELP } from "@/lib/help";

/** Help for students (Phase 5 step 6). */
export default function StudentHelpPage() {
  return (
    <SignedIn area="student">
      <AppShell>
        <PageHeader
          eyebrow="Your projects"
          title="Help"
          description={
            <>
              Short answers to common questions. Still stuck? Ask your class coordinator, or{" "}
              <Link href="/feedback/" className="font-semibold underline">
                tell us what was unclear
              </Link>
              .
            </>
          }
        />
        <HelpTopics topics={STUDENT_HELP} />
      </AppShell>
    </SignedIn>
  );
}
