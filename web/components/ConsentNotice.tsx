"use client";

import { ShieldCheck } from "lucide-react";
import { useState } from "react";
import { errorMessage } from "@/lib/api/client";
import type { Consent } from "@/lib/api/types";
import { useAuth } from "@/lib/auth/AuthProvider";
import { KietLogo } from "./Brand";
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
    <main className="flex min-h-screen items-center justify-center bg-surface px-4 py-10">
      <div className="w-full max-w-xl animate-fade-up rounded-3xl bg-white p-6 ring-1 ring-line sm:p-10">
        <KietLogo className="h-10 w-auto" priority />
        <div className="mt-8 flex size-12 items-center justify-center rounded-2xl bg-navy-900 text-white">
          <ShieldCheck aria-hidden="true" className="size-6" />
        </div>
        <p className="mt-6 inline-flex items-center gap-2 text-xs font-bold uppercase tracking-[0.2em] text-brand-600">
          <span aria-hidden="true" className="h-px w-6 bg-current" />
          Before you start
        </p>
        <h1 className="mt-2 font-display text-3xl font-bold tracking-tight text-navy-900">How we use your details</h1>
        <p className="mt-4 max-w-[75ch] leading-relaxed text-ink">{consent.text}</p>
        {consent.accepted_at && <p className="mt-3 text-sm text-muted">This notice has changed since you last accepted it.</p>}
        {error && (
          <div className="mt-4">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
        <div className="mt-8 flex flex-wrap gap-3">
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
