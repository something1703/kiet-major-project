"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Agenda } from "@/components/events/Agenda";
import { EventCard, EventView } from "@/components/events/EventView";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import { useQuery } from "@/lib/use-query";

/** A student's schedule (docs/plan/06): what to do and when, and the department's events. ?event= opens one. */
export default function SchedulePage() {
  return (
    <SignedIn area="student">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <View />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function View() {
  const id = useSearchParams().get("event");
  if (id) return <EventView id={id} area="student" back={{ href: "/schedule/", label: "Back to your schedule" }} />;
  return <Schedule />;
}

function Schedule() {
  const [showPast, setShowPast] = useState(false);
  const upcoming = useQuery("events-upcoming", () => api.events({ when: "upcoming" }));
  const past = useQuery(showPast ? "events-past" : null, () => api.events({ when: "past" }));
  return (
    <>
      <PageHeader eyebrow="Your projects" title="Schedule" description="Presentations, reviews, workshops and deadlines for you and your team, in Indian time." />
      <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <Panel title="To do" id="todo" description="Your own slots and deadlines, with your department's events.">
          <Agenda />
        </Panel>
        <Panel title="Upcoming events" id="upcoming">
          {upcoming.error && <Notice tone="error">{upcoming.error}</Notice>}
          {!upcoming.data && !upcoming.error && <Loading />}
          {upcoming.data && upcoming.data.length === 0 && <EmptyState title="No events planned yet">Your department publishes them here, and you get an email.</EmptyState>}
          {upcoming.data && upcoming.data.length > 0 && (
            <ul className="space-y-3">
              {upcoming.data.map((event) => (
                <li key={event.id}>
                  <EventCard event={event} href={`/schedule/?event=${event.id}`} />
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
      <div className="mt-8">
        {!showPast ? (
          <Button variant="secondary" onClick={() => setShowPast(true)}>
            Show past events
          </Button>
        ) : (
          <Panel title="Past events" id="past">
            {past.error && <Notice tone="error">{past.error}</Notice>}
            {!past.data && !past.error && <Loading />}
            {past.data && past.data.length === 0 && <p className="text-sm text-muted">No past events.</p>}
            {past.data && past.data.length > 0 && (
              <ul className="grid gap-3 md:grid-cols-2">
                {past.data.map((event) => (
                  <li key={event.id}>
                    <EventCard event={event} href={`/schedule/?event=${event.id}`} />
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        )}
      </div>
    </>
  );
}
