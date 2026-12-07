"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CheckCircle2, Clock, UserPlus } from "lucide-react";
import { KietLogo } from "@/components/Brand";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { ApiError, api, errorMessage } from "@/lib/api/client";
import type { OpenBatch, Registration, RegistrationStatus } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { clearRegistrationToken, getRegistrationToken } from "@/lib/registration";

/**
 * Register for an account (docs/plan/07 §1). Reached from sign-in after Google proves a KIET email that is not on the list.
 * The student fills in their details; their class coordinator or department checks them; then they sign in as usual.
 */
export default function RegisterPage() {
  return (
    <div className="min-h-screen bg-surface px-4 py-10 sm:px-8">
      <div className="mx-auto max-w-xl">
        <Link href="/sign-in/" className="inline-block w-fit rounded-2xl bg-white px-4 py-3 ring-1 ring-line">
          <KietLogo className="h-12 w-auto" />
        </Link>
        <main className="mt-8 rounded-3xl bg-white p-6 ring-1 ring-line sm:p-8">
          <Register />
        </main>
      </div>
    </div>
  );
}

type State = { kind: "loading" } | { kind: "expired"; message: string } | { kind: "ready"; token: string; status: RegistrationStatus };

function Register() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    const saved = getRegistrationToken();
    if (!saved) {
      // Deferred so the effect does not set state synchronously.
      queueMicrotask(() => setState({ kind: "expired", message: "Sign in with your KIET Google account first: the form opens from there." }));
      return;
    }
    let cancelled = false;
    api.myRegistration(saved.token).then(
      (status) => !cancelled && setState({ kind: "ready", token: saved.token, status }),
      (failure: unknown) => {
        if (cancelled) return;
        if (failure instanceof ApiError && failure.code === "registration_expired") clearRegistrationToken();
        setState({ kind: "expired", message: errorMessage(failure) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, []);

  if (state.kind === "loading") return <Loading label="Opening your registration" />;
  if (state.kind === "expired")
    return (
      <>
        <h1 className="font-display text-2xl font-bold text-navy-900">Register for an account</h1>
        <div className="mt-6">
          <Notice tone="warning" title="Sign in again to continue">
            {state.message}
          </Notice>
        </div>
        <ButtonLink href="/sign-in/" variant="primary" className="mt-6">
          Go to sign-in
        </ButtonLink>
      </>
    );

  const { status, token } = state;
  const registration = status.registration;
  const onSaved = (next: RegistrationStatus) => {
    setState({ kind: "ready", token, status: next });
    setEditing(false);
  };

  return (
    <>
      <p className="text-xs font-bold uppercase tracking-[0.2em] text-brand-600">Students</p>
      <h1 className="mt-2 font-display text-2xl font-bold text-navy-900">Register for an account</h1>
      <p className="mt-2 text-sm text-muted">
        Signed in with Google as <span className="font-semibold text-ink">{status.email}</span>.
      </p>
      <div className="mt-6">
        {registration && !editing ? (
          <Submitted registration={registration} canChange={status.open.length > 0} onChange={() => setEditing(true)} />
        ) : status.open.length === 0 ? (
          <Notice tone="info" title="Registration is not open">
            Your department opens registration for each batch before the projects start, and announces it. Come back then, or ask your class
            coordinator.
          </Notice>
        ) : (
          <RegistrationForm token={token} status={status} onSaved={onSaved} onCancel={registration ? () => setEditing(false) : undefined} />
        )}
      </div>
    </>
  );
}

function Submitted({ registration, canChange, onChange }: { registration: Registration; canChange: boolean; onChange: () => void }) {
  const details = (
    <dl className="mt-5 grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
      {[
        ["Name", registration.name],
        ["Roll number", registration.roll_no],
        ["Department", registration.department],
        ["Batch", registration.batch],
        ["Section", registration.section ?? "Not given"],
        ["Phone", registration.phone ?? "Not given"],
      ].map(([label, value]) => (
        <div key={label}>
          <dt className="text-xs font-semibold uppercase tracking-wider text-muted">{label}</dt>
          <dd className="mt-0.5 text-ink">{value}</dd>
        </div>
      ))}
    </dl>
  );
  if (registration.status === "approved")
    return (
      <>
        <Notice tone="success" title="Your account is ready">
          Sign in with Google as usual to see your team and projects.
        </Notice>
        <ButtonLink
          href="/sign-in/"
          variant="primary"
          className="mt-6"
          onClick={() => {
            clearRegistrationToken();
          }}
        >
          <CheckCircle2 aria-hidden="true" className="size-4" />
          Sign in
        </ButtonLink>
      </>
    );
  if (registration.status === "rejected")
    return (
      <>
        <Notice tone="error" title="Your request needs a change">
          <p>{registration.decision_reason}</p>
          <p className="mt-2">Correct your details and send them again.</p>
        </Notice>
        {details}
        {canChange ? (
          <Button className="mt-6" onClick={onChange}>
            Correct and send again
          </Button>
        ) : (
          <p className="mt-6 text-sm text-muted">Registration has closed. Ask your class coordinator.</p>
        )}
      </>
    );
  return (
    <>
      <Notice tone="info" title="Waiting for your department to check it">
        Sent {formatDateTime(registration.submitted_at)}. Your class coordinator or department checks your details against the University&apos;s
        records. We email you when it is decided.
      </Notice>
      {details}
      {canChange && (
        <Button variant="secondary" className="mt-6" onClick={onChange}>
          <Clock aria-hidden="true" className="size-4" />
          Change my details
        </Button>
      )}
    </>
  );
}

function RegistrationForm({
  token,
  status,
  onSaved,
  onCancel,
}: {
  token: string;
  status: RegistrationStatus;
  onSaved: (status: RegistrationStatus) => void;
  onCancel?: () => void;
}) {
  const previous = status.registration;
  const batchKey = (batch: OpenBatch) => `${batch.department_id}:${batch.batch_id}`;
  const first = status.open.find((batch) => previous && batch.batch_id === previous.batch_id && batch.department_id === previous.department_id) ?? status.open[0];
  const [name, setName] = useState(previous?.name ?? status.google_name);
  const [roll, setRoll] = useState(previous?.roll_no ?? "");
  const [phone, setPhone] = useState(previous?.phone ?? "");
  const [chosen, setChosen] = useState(batchKey(first));
  const [section, setSection] = useState(previous?.section_id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const batch = status.open.find((option) => batchKey(option) === chosen) ?? first;

  return (
    <form
      className="space-y-5"
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        setError(null);
        try {
          onSaved(
            await api.submitRegistration(token, {
              name: name.trim(),
              roll_no: roll.trim(),
              phone: phone.trim() || null,
              department_id: batch.department_id,
              batch_id: batch.batch_id,
              section_id: section || null,
            }),
          );
        } catch (failure) {
          setError(errorMessage(failure));
        } finally {
          setBusy(false);
        }
      }}
    >
      <Notice tone="info">
        Use the details in the University&apos;s records: your department checks them before your account opens. Registration closes{" "}
        {formatDateTime(batch.closes_at)}.
      </Notice>
      {error && <Notice tone="error">{error}</Notice>}
      <Field id="name" label="Full name" hint="As on your University ID card.">
        <Input id="name" value={name} onChange={(e) => setName(e.target.value)} required minLength={3} maxLength={120} autoComplete="name" />
      </Field>
      <Field id="roll" label="University roll number">
        <Input id="roll" value={roll} onChange={(e) => setRoll(e.target.value)} required minLength={3} maxLength={32} autoCapitalize="characters" />
      </Field>
      <Field id="batch" label="Department and batch">
        <Select
          id="batch"
          value={chosen}
          onChange={(e) => {
            setChosen(e.target.value);
            setSection("");
          }}
        >
          {status.open.map((option) => (
            <option key={batchKey(option)} value={batchKey(option)}>
              {option.batch.startsWith(option.department) ? option.batch : `${option.department}, ${option.batch}`}
            </option>
          ))}
        </Select>
      </Field>
      {batch.sections.length > 0 && (
        <Field id="section" label="Section" optional>
          <Select id="section" value={section} onChange={(e) => setSection(e.target.value)}>
            <option value="">I don&apos;t know</option>
            {batch.sections.map((option) => (
              <option key={option.id} value={option.id}>
                {option.name}
              </option>
            ))}
          </Select>
        </Field>
      )}
      <Field id="phone" label="Mobile number" optional hint="Your team and mentor see it. Ten digits, e.g. 98765 43210.">
        <Input id="phone" type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} maxLength={20} autoComplete="tel" />
      </Field>
      <div className="flex flex-wrap gap-3 pt-2">
        <Button type="submit" pending={busy}>
          <UserPlus aria-hidden="true" className="size-4" />
          {previous ? "Send again" : "Send for checking"}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
