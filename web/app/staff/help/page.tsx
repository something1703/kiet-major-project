"use client";

import Link from "next/link";
import { AppShell, useActiveRole } from "@/components/AppShell";
import { HelpTopics } from "@/components/HelpTopics";
import { SignedIn } from "@/components/SignedIn";
import { PageHeader } from "@/components/ui/Page";
import { STAFF_HELP } from "@/lib/help";
import { useMe } from "@/lib/auth/AuthProvider";

/** Help for staff (Phase 5 step 6): the acting role's topics first, then the rest. */
export default function StaffHelpPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Help />
      </AppShell>
    </SignedIn>
  );
}

function Help() {
  const me = useMe();
  const active = useActiveRole();
  const held = new Set(me.person.roles.map((role) => role.role));
  const forRole = (topic: (typeof STAFF_HELP)[number], roles: Set<string>) => !topic.roles || topic.roles.some((role) => roles.has(role));
  const mine = STAFF_HELP.filter((topic) => forRole(topic, active ? new Set([active.role]) : held));
  const others = STAFF_HELP.filter((topic) => !mine.includes(topic) && forRole(topic, held));
  return (
    <>
      <PageHeader
        eyebrow="You"
        title="Help"
        description={
          <>
            Short answers for the roles you hold. Something missing or wrong?{" "}
            <Link href="/staff/feedback/" className="font-semibold underline">
              Send feedback
            </Link>
            .
          </>
        }
      />
      <HelpTopics topics={mine} />
      {others.length > 0 && (
        <>
          <h2 className="mb-3 mt-8 text-sm font-semibold uppercase tracking-[0.2em] text-muted">Your other roles</h2>
          <HelpTopics topics={others} />
        </>
      )}
    </>
  );
}
