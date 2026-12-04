"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { useAuth } from "@/lib/auth/AuthProvider";
import { Button } from "./ui/Button";
import { Notice } from "./ui/Notice";
import { ConsentNotice } from "./ConsentNotice";
import { PageSkeleton } from "./PageSkeleton";

type Area = "student" | "staff";

/**
 * Renders its children only for a signed-in person who has accepted the current privacy notice and belongs in this
 * area. Everyone else is sent where they should be: sign-in (and back here afterwards), the notice, or the other area.
 */
export function SignedIn({ area, children }: { area: Area; children: ReactNode }) {
  const { state, reload } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  const isStudent = state.status === "signed_in" && state.me.person.kind === "student";
  const wrongArea = state.status === "signed_in" && (area === "staff" ? isStudent : !isStudent);

  useEffect(() => {
    if (state.status === "signed_out" || state.status === "refused") {
      // Come back here after signing in, unless the person chose to sign out: the next person on this browser
      // should not land on the last person's page.
      const chose = state.status === "signed_out" && state.reason === "signed_out";
      const next = !chose && pathname && pathname !== "/" ? `?next=${encodeURIComponent(pathname)}` : "";
      router.replace(`/sign-in/${next}`);
    } else if (wrongArea) {
      router.replace(area === "staff" ? "/" : "/staff/");
    }
  }, [state, wrongArea, area, pathname, router]);

  if (state.status === "error") {
    return (
      <main className="mx-auto max-w-xl px-4 py-12">
        <Notice tone="error" title="We couldn't load your account" action={<Button variant="secondary" size="sm" onClick={reload}>Try again</Button>}>
          {state.message}
        </Notice>
      </main>
    );
  }
  if (state.status !== "signed_in" || wrongArea) return <PageSkeleton />;
  if (state.me.consent.required) return <ConsentNotice consent={state.me.consent} />;
  return <>{children}</>;
}
