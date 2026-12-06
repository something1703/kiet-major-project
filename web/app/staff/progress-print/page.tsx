"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { Printer } from "lucide-react";
import { KietLogo } from "@/components/Brand";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { api } from "@/lib/api/client";
import { PROGRAMMES } from "@/lib/bank";
import { useQuery } from "@/lib/use-query";

/**
 * The progress sheet for the supervisor's hard-copy file (§9; Phase 3 step 3): A4, KIET header, every entry, and
 * signature lines. "Print" opens the browser's dialog, which also saves it as a PDF.
 */
export default function ProgressPrintPage() {
  return (
    <SignedIn area="staff">
      <Suspense fallback={<Loading />}>
        <Sheet />
      </Suspense>
    </SignedIn>
  );
}

function Sheet() {
  const id = useSearchParams().get("id") ?? "";
  const team = useQuery(id ? `team-${id}` : null, () => api.team(id));
  const sheet = useQuery(id ? `progress-${id}` : null, () => api.progress(id));
  if (team.error || sheet.error) return <Notice tone="error">{team.error ?? sheet.error}</Notice>;
  if (!team.data || !sheet.data) return <Loading />;
  const t = team.data;
  const supervisor = t.mentor_details.find((mentor) => mentor.kind === "supervisor")?.name ?? t.committee ?? "";
  return (
    <div className="mx-auto max-w-[210mm] bg-white p-8 text-[12px] leading-relaxed text-black print:p-0">
      <div className="mb-6 flex justify-end gap-3 print:hidden">
        <Button onClick={() => window.print()}>
          <Printer aria-hidden="true" className="size-4" /> Print
        </Button>
      </div>
      <header className="flex items-center gap-4 border-b-2 border-black pb-3">
        <KietLogo className="h-12 w-auto" />
        <div>
          <p className="text-base font-bold">{PROGRAMMES[t.programme]} · Progress sheet</p>
          <p>
            {t.code} · {t.department} · {t.run}
          </p>
        </div>
      </header>
      <table className="mt-4 w-full border-collapse">
        <tbody>
          <tr>
            <th className="w-40 border border-black px-2 py-1 text-left">Project</th>
            <td className="border border-black px-2 py-1">{t.title || "Not allocated"}</td>
          </tr>
          <tr>
            <th className="border border-black px-2 py-1 text-left">Students</th>
            <td className="border border-black px-2 py-1">{t.member_details.map((m) => `${m.name} (${m.roll_no})`).join(", ")}</td>
          </tr>
          <tr>
            <th className="border border-black px-2 py-1 text-left">Supervisor</th>
            <td className="border border-black px-2 py-1">{supervisor}</td>
          </tr>
        </tbody>
      </table>
      <table className="mt-5 w-full border-collapse">
        <thead>
          <tr>
            {["Date", "Present", "Work reviewed and progress", "Guidance and targets", "Action on previous targets", "Remarks"].map((heading) => (
              <th key={heading} className="border border-black px-2 py-1 text-left align-top">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[...sheet.data.entries].reverse().map((entry) => (
            <tr key={entry.id} className="break-inside-avoid">
              <td className="border border-black px-2 py-1 align-top whitespace-nowrap">{entry.review_date}</td>
              <td className="border border-black px-2 py-1 align-top">{entry.present.map((p) => p.name).join(", ")}</td>
              <td className="border border-black px-2 py-1 align-top whitespace-pre-line">{[entry.work_reviewed, entry.progress].filter(Boolean).join("\n\n")}</td>
              <td className="border border-black px-2 py-1 align-top whitespace-pre-line">{[entry.guidance, entry.targets && `Targets: ${entry.targets}`].filter(Boolean).join("\n\n")}</td>
              <td className="border border-black px-2 py-1 align-top whitespace-pre-line">{entry.action_on_previous}</td>
              <td className="border border-black px-2 py-1 align-top whitespace-pre-line">{entry.remarks}</td>
            </tr>
          ))}
          {sheet.data.entries.length === 0 && (
            <tr>
              <td colSpan={6} className="border border-black px-2 py-4 text-center">
                No reviews recorded.
              </td>
            </tr>
          )}
        </tbody>
      </table>
      <footer className="mt-16 grid grid-cols-2 gap-16">
        {["Supervisor", "Project coordinator"].map((role) => (
          <div key={role} className="border-t border-black pt-1 text-center">
            {role} (signature and date)
          </div>
        ))}
      </footer>
    </div>
  );
}
