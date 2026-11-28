import { useState } from "react";

import { ErrorState, Loading } from "../../components/ui";
import { formatMinutes } from "../../lib/format";
import { useResource } from "../../lib/useResource";
import { formatDate } from "../../lib/when";
import { ColumnChart } from "./Chart";

type Delta = { current: number; other: number; change: number; percent: number | null };
type Facts = { start: string; end: string; days: number; wellbeing: { habits: { name: string; percent: number | null; done: number; due: number }[] } };
type CompareData = {
  kind: string;
  current: Facts;
  previous: Facts;
  last_year: Facts;
  vs_previous: Record<string, Delta>;
  vs_last_year: Record<string, Delta>;
  in_progress: boolean;
};

const KINDS = [
  { value: "7d", label: "7 days" },
  { value: "30d", label: "30 days" },
  { value: "month", label: "This month" },
  { value: "quarter", label: "Quarter" },
  { value: "half_year", label: "6 months" },
  { value: "year", label: "Year" },
];

const ROWS: { key: string; label: string; minutes?: boolean; lowerIsBetter?: boolean; wellbeing?: boolean }[] = [
  { key: "execution.tasks_completed", label: "Tasks completed" },
  { key: "execution.focus_minutes", label: "Focus time", minutes: true },
  { key: "execution.planned_minutes", label: "Time planned", minutes: true },
  { key: "execution.actual_minutes_on_planned", label: "Planned time done", minutes: true },
  { key: "execution.unplanned_focus_minutes", label: "Unplanned focus", minutes: true },
  { key: "execution.tasks_postponed", label: "Postponements", lowerIsBetter: true },
  { key: "direction.goals_completed", label: "Goals completed" },
  { key: "direction.milestones_completed", label: "Milestones reached" },
  { key: "direction.roadmap_items_completed", label: "Roadmap items done" },
  { key: "direction.competency_level_ups", label: "Competency level-ups" },
  { key: "direction.evidence_added", label: "Evidence added" },
  { key: "direction.accomplishments", label: "Achievements" },
  { key: "wellbeing.exercise_minutes", label: "Exercise", minutes: true, wellbeing: true },
  { key: "wellbeing.reading_pages", label: "Pages read", wellbeing: true },
  { key: "reflection.daily_reflections", label: "Daily reflections", wellbeing: true },
];

function Change({ delta, minutes, lowerIsBetter }: { delta: Delta; minutes?: boolean; lowerIsBetter?: boolean }) {
  if (delta.change === 0) return <span className="delta same">no change</span>;
  const better = lowerIsBetter ? delta.change < 0 : delta.change > 0;
  const amount = minutes ? formatMinutes(Math.abs(delta.change)) : Math.abs(delta.change);
  return (
    <span className={`delta ${better ? "up" : "down"}`}>
      {delta.change > 0 ? "▲" : "▼"} {amount}
      {delta.percent !== null && ` (${delta.percent > 0 ? "+" : ""}${delta.percent}%)`}
    </span>
  );
}

/**
 * A period next to the one before it and next to the same dates last year.
 * A period still in progress is compared over the days that have happened.
 */
export function Compare() {
  const [kind, setKind] = useState("month");
  const { data, error, reload } = useResource<CompareData>(`/insights/compare?kind=${kind}`);
  const value = (delta: Delta, minutes?: boolean) => (minutes ? formatMinutes(delta.current) : delta.current);
  return (
    <div className="insights-body">
      <div className="chip-scroll" role="group" aria-label="Period">
        {KINDS.map((option) => (
          <button key={option.value} type="button" className="chip small" aria-pressed={kind === option.value} onClick={() => setKind(option.value)}>
            {option.label}
          </button>
        ))}
      </div>
      {error ? (
        <ErrorState message={error} onRetry={reload} />
      ) : !data ? (
        <Loading label="Comparing periods" />
      ) : (
        <>
          <p className="muted small">
            {formatDate(data.current.start)} – {formatDate(data.current.end)}
            {data.in_progress && " (so far)"} compared with {formatDate(data.previous.start)} – {formatDate(data.previous.end)} and with {formatDate(data.last_year.start)} –{" "}
            {formatDate(data.last_year.end)}. Counted from your records; archived work is never counted as active.
          </p>
          <div className="table-wrap" role="region" aria-label="Comparison table" tabIndex={0}>
            <table className="compare-table">
              <caption className="sr-only">Comparison with the previous period and the same period last year</caption>
              <thead>
                <tr>
                  <th scope="col">Measure</th>
                  <th scope="col">Now</th>
                  <th scope="col">vs before</th>
                  <th scope="col">vs last year</th>
                </tr>
              </thead>
              <tbody>
                {ROWS.map((row, index) => {
                  const previous = data.vs_previous[row.key];
                  const lastYear = data.vs_last_year[row.key];
                  if (!previous) return null;
                  return (
                    <tr key={row.key} className={row.wellbeing && !ROWS[index - 1]?.wellbeing ? "section-start" : ""}>
                      <th scope="row">
                        {row.label}
                        {row.wellbeing && !ROWS[index - 1]?.wellbeing && <small className="muted"> · wellbeing, kept separate</small>}
                      </th>
                      <td>{value(previous, row.minutes)}</td>
                      <td>
                        <Change delta={previous} minutes={row.minutes} lowerIsBetter={row.lowerIsBetter} />
                      </td>
                      <td>
                        <Change delta={lastYear} minutes={row.minutes} lowerIsBetter={row.lowerIsBetter} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {data.current.wellbeing.habits.length > 0 && (
            <section className="panel">
              <h2 className="panel-title">Habit consistency this period</h2>
              <ul className="bars-list">
                {data.current.wellbeing.habits.map((habit) => (
                  <li key={habit.name}>
                    <span>{habit.name}</span>
                    <span className="meter-inline" style={{ ["--fill" as string]: `${habit.percent ?? 0}%` }} aria-hidden="true" />
                    <small>
                      {habit.done}/{habit.due} ({habit.percent ?? 0}%)
                    </small>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}

type Lifetime = {
  since: string;
  years: ({ year: number } & Record<string, number>)[];
  totals: Record<string, number>;
  competency: {
    roadmaps: { id: string; title: string; by_level: number[]; assessed: number }[];
    history: { month: string; assessed: number; competent_or_better: number }[];
  };
};

const LIFETIME: { key: string; label: string; minutes?: boolean }[] = [
  { key: "tasks_completed", label: "Tasks completed" },
  { key: "focus_minutes", label: "Focus time", minutes: true },
  { key: "goals_completed", label: "Goals completed" },
  { key: "milestones_completed", label: "Milestones" },
  { key: "roadmap_items_completed", label: "Roadmap items" },
  { key: "visions_realised", label: "Visions realised" },
  { key: "challenges_completed", label: "Challenges completed" },
  { key: "evidence_added", label: "Evidence" },
  { key: "books_finished", label: "Books and courses finished" },
  { key: "exercise_minutes", label: "Exercise", minutes: true },
];

/** Every calendar year since the first record, and the totals. */
export function LifetimeView() {
  const { data, error, reload } = useResource<Lifetime>("/insights/lifetime");
  const [metric, setMetric] = useState("tasks_completed");
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading your lifetime record" />;
  const chosen = LIFETIME.find((row) => row.key === metric)!;
  const levels = ["Not started", "Aware", "Practising", "Competent", "Proficient"];
  return (
    <div className="insights-body">
      <p className="muted small">Since {formatDate(data.since)}. Each year is a chapter; nothing from earlier years is ever reset.</p>
      <dl className="stat-grid">
        {LIFETIME.map((row) => (
          <div key={row.key} className="stat">
            <dt>{row.label}</dt>
            <dd>{row.minutes ? formatMinutes(data.totals[row.key] ?? 0) : (data.totals[row.key] ?? 0)}</dd>
          </div>
        ))}
      </dl>
      <div className="chip-scroll" role="group" aria-label="Year-over-year measure">
        {LIFETIME.map((row) => (
          <button key={row.key} type="button" className="chip small" aria-pressed={metric === row.key} onClick={() => setMetric(row.key)}>
            {row.label}
          </button>
        ))}
      </div>
      <ColumnChart
        title={`${chosen.label} by year`}
        unit={chosen.minutes ? "minutes" : ""}
        format={chosen.minutes ? formatMinutes : undefined}
        points={data.years.map((year) => ({ label: String(year.year), tick: String(year.year), value: year[metric] ?? 0, detail: `${year.year}` }))}
      />
      {data.competency.roadmaps.length > 0 && (
        <section className="panel" aria-labelledby="competency-title">
          <h2 id="competency-title" className="panel-title">
            Learning competency
          </h2>
          <ul className="direction-list">
            {data.competency.roadmaps.map((roadmap) => (
              <li key={roadmap.id}>
                <a href={`#/roadmaps?open=${roadmap.id}`}>
                  <span className="direction-title">{roadmap.title}</span>
                  <small>
                    {roadmap.by_level
                      .map((count, level) => (count ? `${count} ${levels[level].toLowerCase()}` : ""))
                      .filter(Boolean)
                      .join(" · ")}
                  </small>
                </a>
              </li>
            ))}
          </ul>
          {data.competency.history.length > 1 && (
            <ColumnChart
              title="Items you can do on your own (competent or better)"
              unit="items"
              points={data.competency.history.map((row) => ({ label: row.month, tick: row.month.slice(5), value: row.competent_or_better, track: row.assessed, detail: `${row.assessed} assessed` }))}
              trackLabel="Assessed"
              valueLabel="Competent or better"
            />
          )}
        </section>
      )}
    </div>
  );
}
