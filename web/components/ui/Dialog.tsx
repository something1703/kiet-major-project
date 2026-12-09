"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, X } from "lucide-react";

const tones = {
  success: { ring: "bg-emerald-100 text-emerald-700", Icon: CheckCircle2 },
  error: { ring: "bg-red-100 text-critical", Icon: AlertTriangle },
};

/**
 * A pop-up for something the person must see: a result to acknowledge or a problem to fix. A native <dialog> opened as a
 * modal, so focus stays inside it and Escape closes it. Errors are announced at once to screen readers.
 */
export function Dialog({
  open,
  tone,
  title,
  children,
  actions,
  onClose,
}: {
  open: boolean;
  tone: keyof typeof tones;
  title: string;
  children?: ReactNode;
  actions: ReactNode;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  const { ring, Icon } = tones[tone];

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    if (open && !element.open) element.showModal();
    if (!open && element.open) element.close();
  }, [open]);

  return (
    <dialog
      ref={dialog}
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-body`}
      role={tone === "error" ? "alertdialog" : "dialog"}
      onClose={onClose}
      onClick={(event) => {
        // A tap on the dimmed backdrop (outside the card) closes it.
        if (event.target === event.currentTarget) onClose();
      }}
      className="m-auto max-h-[calc(100dvh-2rem)] w-[min(36rem,calc(100vw-2rem))] overflow-y-auto rounded-3xl bg-white p-0 shadow-2xl backdrop:bg-navy-950/50 backdrop:backdrop-blur-sm"
    >
      <div className="relative p-6 sm:p-8">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="absolute right-4 top-4 inline-flex size-10 items-center justify-center rounded-full text-muted hover:bg-surface hover:text-navy-900"
        >
          <X aria-hidden="true" className="size-5" />
        </button>
        <span aria-hidden="true" className={`mb-4 inline-flex size-14 items-center justify-center rounded-full ${ring}`}>
          <Icon className="size-7" />
        </span>
        <h2 id={`${id}-title`} className="pr-10 font-display text-xl font-bold text-navy-900 sm:text-2xl">
          {title}
        </h2>
        <div id={`${id}-body`} className="mt-3 text-sm leading-relaxed text-ink">
          {children}
        </div>
        <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:flex-wrap sm:justify-end">{actions}</div>
      </div>
    </dialog>
  );
}
