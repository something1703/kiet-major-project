"use client";

import { ShieldCheck } from "lucide-react";
import { useState } from "react";
import { errorMessage } from "@/lib/api/client";
import type { Consent } from "@/lib/api/types";
import { useAuth } from "@/lib/auth/AuthProvider";
import { Button } from "./ui/Button";
import { Notice } from "./ui/Notice";

/** First sign-in, and again whenever the notice changes (Phase 1 step 4; DPDP Act 2023). */
export function ConsentNotice({ consent }: { consent: Consent }) {
  const { acceptConsent, signOut } = useAuth();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function accept() {
    setPending(true);
    setError(null);
    try {
      await acceptConsent(consent.version);
    } catch (failure) {
      setError(errorMessage(failure));
      setPending(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center px-4 py-10 sm:px-6">
      <div className="rounded-card bg-white p-6 ring-1 ring-line">
        <ShieldCheck aria-hidden="true" className="size-8 text-navy-700" />
        <h1 className="mt-3 text-2xl font-semibold text-navy-900">How we use your details</h1>
        <p className="mt-4 max-w-[75ch] text-base leading-relaxed text-ink">{consent.text}</p>
        {consent.accepted_at && <p className="mt-3 text-sm text-muted">This notice has changed since you last accepted it.</p>}
        {error && (
          <div className="mt-4">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
        <div className="mt-6 flex flex-wrap gap-3">
          <Button onClick={accept} pending={pending}>
            I understand, continue
          </Button>
          <Button variant="ghost" onClick={signOut}>
            Sign out
          </Button>
        </div>
      </div>
    </main>
  );
}
