"use client";

import { useState } from "react";
import { Download } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { FeedbackForm } from "@/components/FeedbackForm";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import { useMe } from "@/lib/auth/AuthProvider";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/** Feedback (Phase 5 step 2): staff give theirs; super admins read everyone's, filter and export. */
export default function StaffFeedbackPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Feedback />
      </AppShell>
    </SignedIn>
  );
}

function Feedback() {
  const me = useMe();
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
  return (
    <>
      <PageHeader eyebrow="Reports" title="Feedback" />
      <div className="space-y-8">
        <FeedbackForm defaultRole="mentor" />
        {superAdmin && <Everyone />}
      </div>
    </>
  );
}

function Everyone() {
  const [role, setRole] = useState("");
  const list = useQuery(`feedback-${role}`, () => api.feedback({ role: role || undefined }));
  return (
    <Panel
      title="Everyone's feedback"
      id="all-feedback"
      description={list.data ? `${list.data.count} answers${list.data.average !== null ? ` · average ${list.data.average} of 5` : ""}` : undefined}
      actions={
        <Button size="sm" variant="secondary" onClick={() => void api.exportFeedback()}>
          <Download aria-hidden="true" className="size-4" /> Excel
        </Button>
      }
    >
      <Field id="fb-filter" label="From" className="mb-4 max-w-xs">
        <Select id="fb-filter" value={role} onChange={(event) => setRole(event.target.value)}>
          <option value="">Everyone</option>
          {["student", "mentor", "judge", "coordinator", "admin", "external", "other"].map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </Select>
      </Field>
      {list.error && <Notice tone="error">{list.error}</Notice>}
      {list.loading && !list.data && <Loading />}
      {list.data && (
        <TableFrame label="Feedback" minWidth="min-w-[760px]">
          <thead>
            <tr>
              <th scope="col" className={thClass}>When</th>
              <th scope="col" className={thClass}>Who</th>
              <th scope="col" className={thClass}>Rating</th>
              <th scope="col" className={thClass}>What worked</th>
              <th scope="col" className={thClass}>What to improve</th>
            </tr>
          </thead>
          <tbody>
            {list.data.items.map((item) => (
              <tr key={item.id}>
                <td className={`${tdClass} whitespace-nowrap text-muted`}>{formatDateTime(item.created_at)}</td>
                <td className={tdClass}>
                  {item.name}
                  <span className="block text-xs text-muted">{[item.role, item.department].filter(Boolean).join(" · ")}</span>
                </td>
                <td className={`${tdClass} tabular font-semibold`}>{item.rating} / 5</td>
                <td className={`${tdClass} text-sm`}>{item.worked}</td>
                <td className={`${tdClass} text-sm`}>{item.improve}</td>
              </tr>
            ))}
          </tbody>
        </TableFrame>
      )}
    </Panel>
  );
}
