"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { Ban, MailQuestion, UserX } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { api, errorMessage } from "@/lib/api/client";
import type { DevPerson } from "@/lib/api/types";
import { useAuth, type RefusalCode } from "@/lib/auth/AuthProvider";
import { GOOGLE_CLIENT_ID, renderGoogleButton } from "@/lib/auth/google";
import { DEV_SIGN_IN } from "@/lib/auth/session";
import { ROLE_NAMES } from "@/lib/roles";

/** One Google button, KIET only (Phase 1 step 4). useSearchParams needs a Suspense boundary in a static export. */
export default function SignInPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center px-4 py-10 sm:px-6">
      <Suspense fallback={<Loading />}>
        <SignIn />
      </Suspense>
    </main>
  );
}

/** Only paths inside this site, so a crafted link cannot send someone elsewhere after sign-in. */
function safeNext(value: string | null): string {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}

const REFUSED: Record<RefusalCode, { title: string; Icon: typeof Ban }> = {
  not_on_list: { title: "You're not on the list yet", Icon: MailQuestion },
  not_kiet: { title: "Use your KIET account", Icon: Ban },
  inactive: { title: "Your account isn't active", Icon: UserX },
};

function SignIn() {
  const { state, signInWithGoogle, reload } = useAuth();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));

  useEffect(() => {
    if (state.status === "signed_in") router.replace(next);
  }, [state.status, next, router]);

  if (state.status === "loading" || state.status === "signed_in") return <Loading label="Signing you in" />;

  if (state.status === "refused") {
    const { title, Icon } = REFUSED[state.code];
    return (
      <div className="rounded-card bg-white p-6 ring-1 ring-line">
        <Icon aria-hidden="true" className="size-8 text-navy-700" />
        <h1 className="mt-3 text-2xl font-semibold text-navy-900">{title}</h1>
        <p className="mt-3 text-base text-ink">{state.message}</p>
        <Button variant="secondary" className="mt-6" onClick={reload}>
          Try another account
        </Button>
      </div>
    );
  }

  return (
    <>
      <p className="text-sm font-semibold tracking-wide text-accent-600 uppercase">KIET Deemed to be University</p>
      <h1 className="mt-2 text-2xl font-semibold text-navy-900">Sign in to KIET Projects</h1>
      <p className="mt-3 text-base text-ink">Your Major and Mini Project team, deadlines, marks and remarks, in one place.</p>
      <div className="mt-8 space-y-4 rounded-card bg-white p-6 ring-1 ring-line">
        {state.status === "signed_out" && state.reason === "expired" && <Notice>Your session ended. Please sign in again.</Notice>}
        {state.status === "error" && <Notice tone="error">{state.message}</Notice>}
        <GoogleButton onCredential={signInWithGoogle} />
        <p className="text-sm text-muted">Use your KIET Google account (ending in @kiet.edu). Personal Gmail accounts can&apos;t sign in.</p>
      </div>
      {DEV_SIGN_IN && <DevPicker />}
    </>
  );
}

function GoogleButton({ onCredential }: { onCredential: (credential: string) => void }) {
  const slot = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || !slot.current) return;
    renderGoogleButton(slot.current, onCredential).catch(() => setFailed(true));
  }, [onCredential]);

  if (!GOOGLE_CLIENT_ID) {
    return <Notice tone="warning">Google sign-in isn&apos;t set up on this copy of the portal yet.</Notice>;
  }
  if (failed) {
    return <Notice tone="error">Google sign-in couldn&apos;t load. Check your connection, or allow accounts.google.com, then reload.</Notice>;
  }
  return <div ref={slot} className="min-h-11" />;
}

/** Development only (NEXT_PUBLIC_DEV_SIGN_IN): become any seeded person in one click (Phase 1 step 2). */
function DevPicker() {
  const { signInForDevelopment } = useAuth();
  const [people, setPeople] = useState<DevPerson[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.devPeople().then(setPeople, (failure: unknown) => setError(errorMessage(failure)));
  }, []);

  return (
    <section aria-labelledby="dev-sign-in" className="mt-8 rounded-card border-2 border-dashed border-warning bg-white p-4">
      <h2 id="dev-sign-in" className="font-semibold text-navy-900">
        Development sign-in
      </h2>
      <p className="mt-1 text-sm text-muted">Seeded people (make seed). This box never appears on staging or production.</p>
      {error && <Notice tone="error">{error}</Notice>}
      {!people && !error && <Loading />}
      {people && (
        <ul className="mt-3 max-h-96 divide-y divide-line overflow-y-auto">
          {people.map((person) => (
            <li key={person.email}>
              <button
                type="button"
                onClick={() => signInForDevelopment(person.email)}
                className="flex min-h-11 w-full flex-wrap items-baseline gap-x-2 px-2 py-2 text-left hover:bg-surface"
              >
                <span className="font-medium text-ink">{person.name}</span>
                <span className="text-sm text-muted">
                  {person.roles.length ? person.roles.map((role) => ROLE_NAMES[role]).join(", ") : person.kind} · {person.department ?? "—"}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
