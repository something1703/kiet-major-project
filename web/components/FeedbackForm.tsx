"use client";

import { useState } from "react";
import { Star } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Field, Select, Textarea } from "@/components/ui/form";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";

/** Feedback (Phase 5 step 2; Major Policy §13): a rating and two short answers. */
export function FeedbackForm({ defaultRole }: { defaultRole: string }) {
  const [role, setRole] = useState(defaultRole);
  const [rating, setRating] = useState(0);
  const [worked, setWorked] = useState("");
  const [improve, setImprove] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (done) return <Notice tone="success" title="Thank you">Your feedback goes to the people who run the projects programme.</Notice>;
  return (
    <Panel title="How is it going?" id="feedback" description="Tell KIET what works and what should change. It helps improve the programme each year.">
      <form
        className="space-y-4"
        onSubmit={async (event) => {
          event.preventDefault();
          setError(null);
          try {
            await api.giveFeedback({ role, rating, worked: worked.trim(), improve: improve.trim() });
            setDone(true);
          } catch (failure) {
            setError(errorMessage(failure));
          }
        }}
      >
        <Field id="fb-role" label="You are giving feedback as">
          <Select id="fb-role" value={role} onChange={(event) => setRole(event.target.value)} className="max-w-xs">
            {["student", "mentor", "judge", "coordinator", "admin", "external", "other"].map((r) => (
              <option key={r} value={r}>
                {r[0].toUpperCase() + r.slice(1)}
              </option>
            ))}
          </Select>
        </Field>
        <fieldset>
          <legend className="mb-1 text-sm font-semibold text-navy-900">Overall, from 1 (poor) to 5 (excellent)</legend>
          <div className="flex gap-1">
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                type="button"
                aria-pressed={rating === n}
                aria-label={`${n} of 5`}
                onClick={() => setRating(n)}
                className="flex size-11 items-center justify-center rounded-full hover:bg-surface"
              >
                <Star aria-hidden="true" className={`size-6 ${n <= rating ? "fill-brand-500 text-brand-500" : "text-line"}`} />
              </button>
            ))}
          </div>
        </fieldset>
        <Field id="fb-worked" label="What worked well" optional>
          <Textarea id="fb-worked" className="min-h-20" value={worked} onChange={(event) => setWorked(event.target.value)} />
        </Field>
        <Field id="fb-improve" label="What should improve" optional>
          <Textarea id="fb-improve" className="min-h-20" value={improve} onChange={(event) => setImprove(event.target.value)} />
        </Field>
        {error && <Notice tone="error">{error}</Notice>}
        <Button type="submit" disabled={rating === 0}>
          Send feedback
        </Button>
      </form>
    </Panel>
  );
}
