"use client";

import { useEffect, useId, useRef, useState } from "react";
import { errorMessage } from "@/lib/api/client";
import { Button } from "./ui/Button";
import { Field, Textarea } from "./ui/form";
import { Notice } from "./ui/Notice";

const MIN = 10;

/**
 * The one dialog for every change that needs a reason (ui-ux §3, CLAUDE.md). A native <dialog> opened as a modal:
 * focus stays inside it and Escape closes it. The reason is stored in the activity log with the change.
 */
export function ReasonDialog({
  open,
  title,
  explanation,
  confirmLabel,
  tone = "primary",
  onConfirm,
  onClose,
}: {
  open: boolean;
  title: string;
  explanation: string;
  confirmLabel: string;
  tone?: "primary" | "danger";
  onConfirm: (reason: string) => Promise<void>;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    if (open && !element.open) element.showModal();
    if (!open && element.open) element.close();
  }, [open]);

  const short = reason.trim().length < MIN;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (short) return;
    setPending(true);
    setError(null);
    try {
      await onConfirm(reason.trim());
      setReason("");
      onClose();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby={`${id}-title`}
      onClose={onClose}
      className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-3xl bg-white p-0 shadow-2xl backdrop:bg-navy-950/50 backdrop:backdrop-blur-sm"
    >
      <form onSubmit={submit} className="space-y-5 p-6 sm:p-8">
        <div>
          <h2 id={`${id}-title`} className="font-display text-xl font-bold text-navy-900">
            {title}
          </h2>
          <p className="mt-2 text-sm text-muted">{explanation}</p>
        </div>
        <Field id={`${id}-reason`} label="Reason" hint={`Kept in the activity log. At least ${MIN} characters, so anyone reading it later understands why.`}>
          <Textarea id={`${id}-reason`} value={reason} onChange={(event) => setReason(event.target.value)} aria-describedby={`${id}-reason-hint`} />
        </Field>
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex flex-wrap justify-end gap-3">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant={tone} pending={pending} disabled={short}>
            {confirmLabel}
          </Button>
        </div>
      </form>
    </dialog>
  );
}
