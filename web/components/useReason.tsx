"use client";

import { useState } from "react";
import { ReasonDialog } from "./ReasonDialog";

/** One pending change waiting for its reason. */
export type PendingChange = { title: string; explanation: string; confirm: string; tone?: "primary" | "danger"; run: (reason: string) => Promise<unknown> };

/** Ask for a reason, then run the change and call onDone: `ask({...})` opens the dialog; render `dialog` once. */
export function useReason(onDone: () => void) {
  const [pending, setPending] = useState<PendingChange | null>(null);
  const dialog = (
    <ReasonDialog
      open={pending !== null}
      title={pending?.title ?? ""}
      explanation={pending?.explanation ?? ""}
      confirmLabel={pending?.confirm ?? "Save"}
      tone={pending?.tone}
      onClose={() => setPending(null)}
      onConfirm={async (reason) => {
        if (!pending) return;
        await pending.run(reason);
        onDone();
      }}
    />
  );
  return { ask: setPending, dialog };
}
