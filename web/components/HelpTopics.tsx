import type { HelpTopic } from "@/lib/help";

/** Help topics as collapsible sections (native <details>: keyboard and screen-reader friendly without script). */
export function HelpTopics({ topics }: { topics: HelpTopic[] }) {
  return (
    <div className="grid gap-3">
      {topics.map((topic) => (
        <details key={topic.id} id={topic.id} className="group rounded-3xl bg-white p-5 shadow-sm ring-1 ring-line open:ring-navy-900/20">
          <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 text-base font-semibold text-navy-900">
            {topic.title}
            <span aria-hidden="true" className="text-muted transition group-open:rotate-45">
              +
            </span>
          </summary>
          <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm leading-6">
            {topic.steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          {topic.note && <p className="mt-3 rounded-2xl bg-surface p-3 text-sm">{topic.note}</p>}
        </details>
      ))}
    </div>
  );
}
