import { Mail, Phone } from "lucide-react";
import type { ReactNode } from "react";

/**
 * A person on a team page (ui-ux §3 ContactCard): name, what they are, and tap-to-mail / tap-to-call when the reader may
 * see contact details. Phone numbers are shown only on the pages roles-and-permissions allows.
 */
export function ContactCard({
  name,
  label,
  detail,
  email,
  phone,
  actions,
}: {
  name: string;
  label: ReactNode;
  detail?: string | null;
  email?: string | null;
  phone?: string | null;
  actions?: ReactNode;
}) {
  const initials = name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
  return (
    <div className="flex h-full flex-col rounded-2xl bg-white p-4 ring-1 ring-line">
      <div className="flex items-start gap-3">
        <span aria-hidden="true" className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-navy-900 font-display text-sm font-bold text-white">
          {initials}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold text-ink">{name}</p>
          <p className="text-xs font-semibold uppercase tracking-wider text-brand-600">{label}</p>
          {detail && <p className="mt-0.5 text-xs text-muted">{detail}</p>}
        </div>
      </div>
      {(email || phone) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {email && (
            <a href={`mailto:${email}`} className="inline-flex min-h-11 items-center gap-2 rounded-full bg-surface px-4 text-sm font-semibold text-navy-900 ring-1 ring-line hover:ring-navy-900/30">
              <Mail aria-hidden="true" className="size-4" />
              <span className="sr-only">Email </span>
              <span className="max-w-[14rem] truncate">{email}</span>
            </a>
          )}
          {phone && (
            <a href={`tel:${phone}`} className="inline-flex min-h-11 items-center gap-2 rounded-full bg-surface px-4 text-sm font-semibold text-navy-900 ring-1 ring-line hover:ring-navy-900/30">
              <Phone aria-hidden="true" className="size-4" />
              <span className="sr-only">Call </span>
              {phone.replace(/^\+91(\d{5})(\d{5})$/, "+91 $1 $2")}
            </a>
          )}
        </div>
      )}
      {actions && <div className="mt-auto flex flex-wrap gap-2 pt-3">{actions}</div>}
    </div>
  );
}
