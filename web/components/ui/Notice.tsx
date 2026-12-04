import type { ReactNode } from "react";
import { CircleAlert, CircleCheck, Info, LoaderCircle, TriangleAlert } from "lucide-react";

// Copied from InnoTech26 (components/ui/Notice.tsx). Status is never colour alone: always an icon and words (ui-ux §8).
type Tone = "error" | "info" | "success" | "warning";

const tones: Record<Tone, { box: string; Icon: typeof Info }> = {
  error: { box: "border-critical bg-critical/5 text-ink", Icon: CircleAlert },
  info: { box: "border-navy-700 bg-navy-700/5 text-ink", Icon: Info },
  success: { box: "border-good bg-good/5 text-ink", Icon: CircleCheck },
  warning: { box: "border-warning bg-warning/5 text-ink", Icon: TriangleAlert },
};

const iconColour: Record<Tone, string> = { error: "text-critical", info: "text-navy-700", success: "text-good", warning: "text-warning" };

/** A ruled message: what happened and what to do next. Errors use role="alert"; the rest are polite status messages. */
export function Notice({ tone = "info", title, children, action }: { tone?: Tone; title?: string; children?: ReactNode; action?: ReactNode }) {
  const { box, Icon } = tones[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`flex flex-wrap items-start gap-3 rounded-input border-l-4 px-4 py-3 text-sm ${box}`}>
      <Icon aria-hidden="true" className={`mt-0.5 size-4 shrink-0 ${iconColour[tone]}`} />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={title ? "mt-0.5" : ""}>{children}</div>}
      </div>
      {action}
    </div>
  );
}

/** For waits inside a page; whole pages use a skeleton of their layout instead (ui-ux §6). */
export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <p role="status" className="flex items-center gap-2 py-10 text-sm text-muted">
      <LoaderCircle aria-hidden="true" className="size-4 animate-spin text-accent-500" />
      {label}…
    </p>
  );
}
