import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { api, APIError, type UsageStats } from "../lib/api";
import { usePageTitle } from "../lib/usePageTitle";
import { NotFoundPage } from "./NotFoundPage";

/** Usage totals for the owner (STATS_OWNER_EMAILS). Anyone else sees the ordinary "not found" page. */
export function StatsPage() {
  usePageTitle("Usage");
  const [stats, setStats] = useState<UsageStats | null>(null);
  const [error, setError] = useState<"hidden" | "failed" | null>(null);

  useEffect(() => {
    api
      .stats()
      .then(setStats)
      .catch((err) => setError(err instanceof APIError && err.status === 404 ? "hidden" : "failed"));
  }, []);

  if (error === "hidden") return <NotFoundPage />;
  if (error === "failed") {
    return <p role="alert" className="p-8 text-center text-sm text-clay-500">Couldn't load the numbers. Please try again.</p>;
  }
  if (!stats) {
    return (
      <div role="status" className="flex h-full items-center justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-ink-500" aria-hidden="true" />
        <span className="sr-only">Loading…</span>
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl px-4 py-8 md:px-6">
        <h1 className="font-serif text-3xl font-semibold tracking-tight text-ink-900">Usage</h1>
        <p className="mt-2 text-sm text-ink-600">Totals only. Your own and test accounts aren't counted.</p>

        <Section
          title="Accounts"
          rows={[
            ["Signed up", stats.accounts],
            ["Sent at least one message", stats.accounts_that_sent_a_message],
            ["Active in the last 7 days", stats.active_last_7_days],
            ["Messages sent", stats.messages],
            ["Safety responses shown", stats.safety_responses],
          ]}
        />
        <Section
          title="Demo visits"
          note={stats.demo.counted_since ? `Counted since ${stats.demo.counted_since}.` : "None counted yet."}
          rows={[
            ["Demos started", stats.demo.started],
            ["Messages sent", stats.demo.messages],
            ["Safety responses shown", stats.demo.safety_responses],
          ]}
        />
        <p className="mt-6 text-sm text-ink-600">
          A safety response means CareWise showed crisis support. Some come from people testing it or from
          false alarms, so it isn't a count of real crises. One visitor can start several demos.
        </p>
      </div>
    </div>
  );
}

function Section({ title, note, rows }: { title: string; note?: string; rows: [string, number][] }) {
  return (
    <section className="card mt-6">
      <h2 className="font-serif text-xl font-semibold text-ink-900">{title}</h2>
      {note && <p className="mt-1 text-xs text-ink-600">{note}</p>}
      <dl className="mt-3 divide-y divide-sand-200">
        {rows.map(([label, value]) => (
          <div key={label} className="flex items-baseline justify-between gap-4 py-2.5">
            <dt className="text-sm text-ink-700">{label}</dt>
            <dd className="font-serif text-2xl font-semibold tabular-nums text-ink-900">{value.toLocaleString()}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
