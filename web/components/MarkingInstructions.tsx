import { Megaphone } from "lucide-react";

/**
 * The department's instructions to the people marking: for everyone marking the phase, and for the reader's panel only.
 * Shown on the judge home and at the top of every team's marking sheet. Nothing when there are none.
 */
export function MarkingInstructions({ everyone, panel, panelName }: { everyone?: string | null; panel?: string | null; panelName?: string }) {
  if (!everyone && !panel) return null;
  return (
    <section aria-label="Instructions from the department" className="rounded-3xl bg-brand-50 p-4 ring-1 ring-brand-300 sm:p-5">
      <p className="flex items-center gap-2 text-sm font-bold text-brand-700">
        <Megaphone aria-hidden="true" className="size-4" />
        Instructions from the department
      </p>
      <div className="mt-2 space-y-2 text-sm text-ink">
        {everyone && <p className="whitespace-pre-line">{everyone}</p>}
        {panel && (
          <p className="whitespace-pre-line">
            <span className="font-semibold text-navy-900">{panelName ? `For ${panelName}: ` : "For your panel: "}</span>
            {panel}
          </p>
        )}
      </div>
    </section>
  );
}
