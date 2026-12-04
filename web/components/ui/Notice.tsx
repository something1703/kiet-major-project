import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, LoaderCircle, XCircle } from "lucide-react";

// After InnoTech26's notices: a soft rounded block with an icon. Status is never colour alone (ui-ux §8).
const tones = {
  info: { box: "bg-navy-900/[0.04] text-navy-900 ring-navy-900/10", Icon: Info },
  success: { box: "bg-emerald-50 text-emerald-900 ring-emerald-100", Icon: CheckCircle2 },
  warning: { box: "bg-amber-50 text-amber-900 ring-amber-100", Icon: AlertTriangle },
  error: { box: "bg-red-50 text-red-900 ring-red-100", Icon: XCircle },
};

/** What happened and what to do next. Errors are announced to screen readers at once; the rest politely. */
export function Notice({ tone = "info", title, children, action }: { tone?: keyof typeof tones; title?: string; children?: ReactNode; action?: ReactNode }) {
  const { box, Icon } = tones[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`flex flex-wrap items-start gap-3 rounded-2xl p-4 text-sm ring-1 ${box}`}>
      <Icon aria-hidden="true" className="mt-px size-5 shrink-0" />
      <div className="min-w-0 flex-1 leading-relaxed">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={title ? "mt-1 opacity-90" : ""}>{children}</div>}
      </div>
      {action}
    </div>
  );
}

/** For waits inside a page; whole pages use a skeleton of their layout instead (ui-ux §6). */
export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <p role="status" className="flex items-center gap-2 py-10 text-sm font-semibold text-navy-800">
      <LoaderCircle aria-hidden="true" className="size-4 animate-spin text-brand-500" />
      {label}…
    </p>
  );
}
