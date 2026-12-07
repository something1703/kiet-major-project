"use client";

import Image from "next/image";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Ban, ClipboardCheck, LoaderCircle, MailQuestion, MessageSquareText, RefreshCw, UserPlus, Users, UserX } from "lucide-react";
import { KietLogo, Wordmark } from "@/components/Brand";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { api, errorMessage } from "@/lib/api/client";
import type { DevPerson } from "@/lib/api/types";
import { useAuth, type RefusalCode } from "@/lib/auth/AuthProvider";
import { GOOGLE_CLIENT_ID, renderGoogleButton } from "@/lib/auth/google";
import { DEV_SIGN_IN } from "@/lib/auth/session";
import { saveRegistrationToken } from "@/lib/registration";
import { ROLE_NAMES } from "@/lib/roles";

/** Sign-in (Phase 1 step 4), after InnoTech26's split sign-in screen. useSearchParams needs Suspense in a static export. */
export default function SignInPage() {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_1.1fr]">
      <BrandPanel />
      <main className="flex items-center bg-white px-4 py-10 sm:px-10 lg:py-16">
        <div className="mx-auto w-full max-w-md">
          <Suspense fallback={<Loading />}>
            <SignIn />
          </Suspense>
        </div>
      </main>
    </div>
  );
}

const FACTS = [
  { Icon: Users, label: "Your team, mentor and their contacts in one place" },
  { Icon: ClipboardCheck, label: "Deadlines, submissions and presentation slots" },
  { Icon: MessageSquareText, label: "Your marks, with every remark, once they are published" },
];

function BrandPanel() {
  return (
    <aside className="relative isolate overflow-hidden bg-navy-950 px-6 py-8 text-white sm:px-10 lg:py-12">
      <Image src="/images/kiet/campus-walkway.jpg" alt="" fill priority sizes="(min-width: 1024px) 45vw, 100vw" className="-z-20 object-cover" />
      <div className="absolute inset-0 -z-10 bg-gradient-to-br from-navy-950 via-navy-950/90 to-navy-900/70" />
      <div aria-hidden="true" className="bg-grid absolute inset-0 -z-10" />
      <div aria-hidden="true" className="absolute -left-24 bottom-0 -z-10 h-72 w-72 rounded-full bg-brand-500/20 blur-3xl" />
      <div className="flex h-full flex-col">
        <div className="w-fit rounded-2xl bg-white px-4 py-3">
          <KietLogo className="h-14 w-auto sm:h-16" priority />
        </div>
        <div className="my-8 lg:my-auto">
          <Wordmark light className="text-3xl sm:text-4xl" />
          <p className="mt-4 max-w-md font-display text-xl font-bold leading-snug sm:text-2xl">
            Major and Mini Projects, from <span className="text-brand-400">idea</span> to <span className="text-brand-400">final marks</span>.
          </p>
          <ul className="mt-8 hidden space-y-3 sm:block">
            {FACTS.map(({ Icon, label }) => (
              <li key={label} className="flex items-center gap-3 text-sm text-slate-300">
                <Icon aria-hidden="true" className="size-[18px] shrink-0 text-brand-400" />
                {label}
              </li>
            ))}
          </ul>
        </div>
        <p className="hidden text-xs text-slate-400 lg:block">KIET Deemed to be University, Delhi-NCR, Ghaziabad</p>
      </div>
    </aside>
  );
}

/** Only paths inside this site, so a crafted link cannot send someone elsewhere after sign-in. */
function safeNext(value: string | null): string {
  // Browsers read "/\host" as "//host", so backslashes, whitespace and control characters are refused too (as InnoTech26).
  return value && /^\/(?![/\\])[^\\\s\u0000-\u001f]*$/.test(value) ? value : "/";
}

const REFUSED: Record<RefusalCode, { title: string; Icon: typeof Ban }> = {
  not_on_list: { title: "You're not on the list yet", Icon: MailQuestion },
  not_kiet: { title: "Use your KIET account", Icon: Ban },
  inactive: { title: "Your account isn't active", Icon: UserX },
};

function Eyebrow({ children }: { children: string }) {
  return (
    <p className="mb-3 inline-flex items-center gap-2 text-xs font-bold uppercase tracking-[0.2em] text-brand-600">
      <span aria-hidden="true" className="h-px w-6 bg-current" />
      {children}
    </p>
  );
}

function SignIn() {
  const { state, signInWithGoogle, reload } = useAuth();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  // The last Google credential: a student refused as "not on the list" registers with it (docs/plan/07).
  const [credential, setCredential] = useState<string | null>(null);
  const onCredential = useCallback(
    (value: string) => {
      setCredential(value);
      return signInWithGoogle(value);
    },
    [signInWithGoogle],
  );

  useEffect(() => {
    if (state.status === "signed_in") router.replace(next);
  }, [state.status, next, router]);

  if (state.status === "refused") {
    const { title, Icon } = REFUSED[state.code];
    return (
      <div>
        <Icon aria-hidden="true" className="size-10 text-brand-600" />
        <h1 className="mt-4 font-display text-3xl font-bold tracking-tight text-ink">{title}</h1>
        {state.code === "not_on_list" ? (
          <>
            <p className="mt-3 text-muted">
              Students can register for an account while their department has registration open. Your class coordinator or department checks it,
              then you sign in as usual.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              {credential && <RegisterButton credential={credential} />}
              <Button variant="secondary" onClick={reload}>
                Try another account
              </Button>
            </div>
            <p className="mt-6 text-sm text-muted">Staff: ask your department admin to add you.</p>
          </>
        ) : (
          <>
            <p className="mt-3 text-muted">{state.message}</p>
            <Button variant="secondary" className="mt-8" onClick={reload}>
              Try another account
            </Button>
          </>
        )}
      </div>
    );
  }

  const busy = state.status === "loading" || state.status === "signed_in";
  return (
    <>
      <Eyebrow>KIET Deemed to be University</Eyebrow>
      <h1 className="font-display text-3xl font-bold tracking-tight text-ink sm:text-4xl">Sign in</h1>
      <p className="mt-3 text-muted">Students, mentors, judges and coordinators all sign in with their KIET Google account.</p>
      <div className="mt-8 space-y-4">
        {state.status === "signed_out" && state.reason === "expired" && (
          <Notice title="Your session has ended">Please sign in again to continue.</Notice>
        )}
        {state.status === "error" && <Notice tone="error">{state.message}</Notice>}
        <GoogleButton busy={busy} onCredential={onCredential} />
        {busy && (
          <p role="status" className="flex items-center justify-center gap-2 text-sm font-semibold text-navy-800">
            <LoaderCircle aria-hidden="true" className="size-4 animate-spin text-brand-500" />
            Signing you in…
          </p>
        )}
        <p className="rounded-2xl bg-surface p-4 text-sm leading-relaxed text-muted">
          Use your official <span className="font-semibold text-ink">@kiet.edu</span> account. Personal Gmail accounts can&apos;t sign in, even with a
          kiet.edu address.
        </p>
        <p className="text-sm text-muted">
          New student? Sign in with Google first: if you are not on the list yet, you can register for an account while your department has
          registration open.
        </p>
      </div>
      {DEV_SIGN_IN && <DevPicker />}
    </>
  );
}

/** Asks the API for a registration token with the same Google credential, then opens the form. */
function RegisterButton({ credential }: { credential: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="w-full space-y-3">
      {error && <Notice tone="error">{error}</Notice>}
      <Button
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          setError(null);
          try {
            saveRegistrationToken(await api.registrationStart(credential));
            router.push("/register/");
          } catch (failure) {
            setError(errorMessage(failure));
            setBusy(false);
          }
        }}
      >
        <UserPlus aria-hidden="true" className="size-4" />
        {busy ? "Opening the form…" : "Register for an account"}
      </Button>
    </div>
  );
}

/** Google's own button (Google Identity Services). Says so, with a retry, if it cannot load. */
function GoogleButton({ busy, onCredential }: { busy: boolean; onCredential: (credential: string) => void }) {
  const slot = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "failed">("loading");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || !slot.current) return;
    let cancelled = false;
    renderGoogleButton(slot.current, onCredential)
      .then(() => !cancelled && setStatus("ready"))
      .catch(() => !cancelled && setStatus("failed"));
    return () => {
      cancelled = true;
    };
  }, [onCredential, attempt]);

  if (!GOOGLE_CLIENT_ID) {
    return (
      <button type="button" disabled className="flex min-h-12 w-full cursor-not-allowed items-center justify-center gap-3 rounded-full border border-line bg-white px-6 font-semibold text-ink opacity-50 shadow-sm">
        <GoogleMark />
        Sign in with Google (not set up on this copy yet)
      </button>
    );
  }
  if (status === "failed") {
    return (
      <div className="space-y-3">
        <Notice tone="error" title="Google sign-in couldn't load">
          Check your internet connection. If you use an ad or content blocker, allow accounts.google.com for this site, then try again.
        </Notice>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => {
            setStatus("loading");
            setAttempt((n) => n + 1);
          }}
        >
          <RefreshCw aria-hidden="true" className="size-4" />
          Try again
        </Button>
      </div>
    );
  }
  return <div ref={slot} aria-busy={busy} className={`flex min-h-11 justify-center ${busy ? "pointer-events-none opacity-50" : ""}`} />;
}

function GoogleMark() {
  return (
    <svg aria-hidden="true" viewBox="0 0 48 48" className="size-5">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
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
    <section aria-labelledby="dev-sign-in" className="mt-10 rounded-3xl border-2 border-dashed border-amber-300 bg-amber-50/40 p-5">
      <h2 id="dev-sign-in" className="font-display text-lg font-bold text-navy-900">
        Development sign-in
      </h2>
      <p className="mt-1 text-sm text-muted">Seeded people (make seed). This box never appears on staging or production.</p>
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {!people && !error && <Loading />}
      <DevRegister />
      {people && (
        <ul className="mt-3 max-h-96 divide-y divide-line overflow-y-auto rounded-2xl bg-white ring-1 ring-line">
          {people.map((person) => (
            <li key={person.email}>
              <button type="button" onClick={() => signInForDevelopment(person.email)} className="flex min-h-11 w-full flex-wrap items-baseline gap-x-2 px-4 py-2.5 text-left hover:bg-surface">
                <span className="font-semibold text-ink">{person.name}</span>
                <span className="text-sm text-muted">
                  {person.roles.length ? person.roles.map((role) => ROLE_NAMES[role]).join(", ") : "Student"} · {person.department ?? "—"}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Development only: open the registration form as a new KIET student (no Google). */
function DevRegister() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="mt-3 flex flex-wrap items-end gap-2"
      onSubmit={async (event) => {
        event.preventDefault();
        setError(null);
        try {
          saveRegistrationToken(await api.devRegistrationStart(email, ""));
          router.push("/register/");
        } catch (failure) {
          setError(errorMessage(failure));
        }
      }}
    >
      <label className="flex-1 text-sm">
        <span className="font-semibold text-ink">Register as a new student</span>
        <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="new.student@kiet.edu" className="mt-1 block min-h-11 w-full rounded-xl border border-line px-3" />
      </label>
      <Button type="submit" variant="secondary" size="sm">
        Open form
      </Button>
      {error && <p className="w-full text-sm text-critical">{error}</p>}
    </form>
  );
}
