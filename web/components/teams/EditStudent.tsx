"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Field, Input, Textarea } from "@/components/ui/form";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { TeamDetail } from "@/lib/api/types";

type Member = TeamDetail["member_details"][number];

/**
 * A student's details, changed by their guide or a super admin with a reason (11 Dec 2026). Only a super admin changes
 * the email the student signs in with. Every change is in the activity log.
 */
export function EditStudent({ member, superAdmin, onCancel, onSaved }: { member: Member; superAdmin: boolean; onCancel: () => void; onSaved: (message: string) => void }) {
  const [name, setName] = useState(member.name);
  const [roll, setRoll] = useState(member.roll_no ?? "");
  const [phone, setPhone] = useState(member.phone ?? "");
  const [email, setEmail] = useState(member.email ?? "");
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const changes: Record<string, string> = {};
    if (name.trim() !== member.name) changes.name = name.trim();
    if (roll.trim() !== (member.roll_no ?? "")) changes.roll_no = roll.trim();
    if (phone.trim() !== (member.phone ?? "")) changes.phone = phone.trim();
    if (superAdmin && email.trim() && email.trim() !== (member.email ?? "")) changes.email = email.trim();
    if (Object.keys(changes).length === 0) {
      setError("Nothing has changed.");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await api.editStudent(member.person_id, { ...changes, reason: reason.trim() });
      onSaved(`${name.trim()}'s details are saved.`);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  const id = `edit-${member.person_id}`;
  return (
    <Panel title={`Edit ${member.name}'s details`} id={id} description="Only the team's guide or a super admin changes these. The reason is kept in the activity log.">
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <Field id={`${id}-name`} label="Full name">
          <Input id={`${id}-name`} required minLength={2} maxLength={120} value={name} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Field id={`${id}-roll`} label="Roll number">
          <Input id={`${id}-roll`} minLength={3} maxLength={32} value={roll} onChange={(event) => setRoll(event.target.value)} />
        </Field>
        <Field id={`${id}-phone`} label="Phone" optional>
          <Input id={`${id}-phone`} type="tel" maxLength={13} value={phone} onChange={(event) => setPhone(event.target.value)} />
        </Field>
        {superAdmin && (
          <Field id={`${id}-email`} label="Sign-in email" hint="They sign in with this address from now on.">
            <Input id={`${id}-email`} type="email" maxLength={254} value={email} onChange={(event) => setEmail(event.target.value)} />
          </Field>
        )}
        <Field id={`${id}-reason`} label="Reason for the change" className="sm:col-span-2">
          <Textarea id={`${id}-reason`} required minLength={10} maxLength={2000} rows={2} value={reason} onChange={(event) => setReason(event.target.value)} />
        </Field>
        {error && (
          <div className="sm:col-span-2">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
        <div className="flex flex-wrap gap-2 sm:col-span-2">
          <Button type="submit" pending={pending} disabled={pending || reason.trim().length < 10}>
            Save details
          </Button>
          <Button type="button" variant="ghost" onClick={onCancel} disabled={pending}>
            Cancel
          </Button>
        </div>
      </form>
    </Panel>
  );
}
