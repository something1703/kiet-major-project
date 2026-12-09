import type { ReactNode } from "react";

// After InnoTech26's PageHeading / PageHeader, Panel, SectionTitle, Pill, TableFrame and EmptyState.

/** The heading of every page: an orange eyebrow over a bold title, and actions on the right on wide screens. */
export function PageHeader({ eyebrow, title, description, actions }: { eyebrow?: string; title: ReactNode; description?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <p className="mb-2 inline-flex items-center gap-2 text-xs font-bold uppercase tracking-[0.2em] text-brand-600">
            <span aria-hidden="true" className="h-px w-6 bg-current" />
            {eyebrow}
          </p>
        )}
        <h1 className="break-words font-display text-3xl font-bold tracking-tight text-navy-900 sm:text-4xl">{title}</h1>
        {description && <div className="mt-2 max-w-2xl text-muted">{description}</div>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap gap-3">{actions}</div>}
    </header>
  );
}

/** A white rounded panel grouping related content. */
export function Panel({ title, description, actions, children, className = "", id }: { title?: string; description?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section aria-labelledby={title && id ? id : undefined} className={`rounded-3xl bg-white p-5 ring-1 ring-line sm:p-7 ${className}`}>
      {(title || actions) && (
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            {title && (
              <h2 id={id} className="font-display text-xl font-bold text-navy-900">
                {title}
              </h2>
            )}
            {description && <div className="mt-1 text-sm text-muted">{description}</div>}
          </div>
          {actions}
        </div>
      )}
      <div className={title || actions ? "mt-5" : ""}>{children}</div>
    </section>
  );
}

/** A heading between blocks on a page. */
export function SectionTitle({ title, meta, id }: { title: string; meta?: ReactNode; id?: string }) {
  return (
    <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <h2 id={id} className="font-display text-lg font-bold text-navy-900">
        {title}
      </h2>
      {meta && <div className="text-xs text-muted">{meta}</div>}
    </div>
  );
}

const pillTones = {
  slate: "bg-slate-100 text-slate-700 ring-slate-200",
  green: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  red: "bg-red-50 text-red-700 ring-red-200",
  orange: "bg-brand-50 text-brand-700 ring-brand-100",
  sky: "bg-sky-50 text-sky-800 ring-sky-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200",
  navy: "bg-navy-900 text-white ring-navy-900",
};

/** A small rounded label for a state. Always a word, never colour alone. */
export function Pill({ tone = "slate", children }: { tone?: keyof typeof pillTones; children: ReactNode }) {
  return <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${pillTones[tone]}`}>{children}</span>;
}

export const thClass = "whitespace-nowrap border-b border-line bg-surface px-4 py-3 text-left text-[11px] font-semibold uppercase tracking-wider text-muted";
export const tdClass = "border-b border-line px-4 py-3 align-top";

/** A white panel whose table scrolls sideways inside itself on narrow screens. */
export function TableFrame({ label, children, minWidth = "min-w-[640px]" }: { label: string; children: ReactNode; minWidth?: string }) {
  return (
    <div className="relative overflow-x-auto rounded-2xl bg-white ring-1 ring-line" role="region" aria-label={label} tabIndex={0}>
      <table className={`w-full ${minWidth} border-separate border-spacing-0 text-sm`}>{children}</table>
    </div>
  );
}

/** One sentence of why it is empty, and one action (ui-ux §6). */
export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-line bg-white px-4 py-10 text-center">
      <p className="font-display text-base font-semibold text-navy-900">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-md text-sm text-muted">{children}</div>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}
