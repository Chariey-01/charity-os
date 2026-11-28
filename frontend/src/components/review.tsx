import { FormEvent, useState } from "react";

import { patch, post } from "../lib/api";
import { KIND_LABEL, QUESTIONS } from "../lib/reviews";
import { formatMinutes } from "../lib/format";
import { useSubmit } from "../lib/forms";
import type { PeriodReview, ReviewAnswers, ReviewKind } from "../lib/types";
import { useResource } from "../lib/useResource";
import { formatDate } from "../lib/when";
import { Field, FormActions } from "./forms";
import { ErrorState, Loading, Sheet } from "./ui";

const ASSESSMENTS = [
  ["on_track", "On track"],
  ["at_risk", "At risk"],
  ["off_track", "Off track"],
  ["blocked", "Blocked"],
] as const;

const DECISIONS = [
  ["continue", "Continue as planned"],
  ["adjust", "Adjust the plan"],
  ["pause", "Pause"],
  ["complete", "Mark complete"],
  ["let_go", "Let it go"],
] as const;

type Prepared = {
  kind: ReviewKind;
  period_start: string;
  period_end: string;
  facts: Record<string, unknown>;
  existing?: string | null;
  previous?: { id: string; title: string; change_next: string } | null;
};

const n = (value: unknown) => (typeof value === "number" ? value : 0);
const list = (value: unknown) => (Array.isArray(value) ? (value as unknown[]) : []);

function Titles({ items, more }: { items: unknown[]; more?: number }) {
  if (!items.length) return null;
  return (
    <ul className="fact-titles">
      {items.map((item, index) => (
        <li key={index}>{typeof item === "string" ? item : (item as { title: string; times?: number }).title + ((item as { times?: number }).times ? ` (${(item as { times: number }).times}×)` : "")}</li>
      ))}
      {more ? <li className="muted">and {more} more</li> : null}
    </ul>
  );
}

/** What the records say about the period or subject. Counts only; nothing estimated. */
export function FactsSummary({ facts, kind }: { facts: Record<string, unknown>; kind: ReviewKind }) {
  if (kind === "goal") {
    const progress = (facts.progress ?? {}) as { ratio: number | null; basis: string; milestones_done: number; milestones_total: number };
    return (
      <dl className="facts">
        <div><dt>Progress</dt><dd>{progress.ratio === null || progress.ratio === undefined ? "No measure yet" : `${Math.round(progress.ratio * 100)}% (${progress.basis})`}</dd></div>
        <div><dt>Milestones done</dt><dd>{list(facts.milestones_completed).length}</dd></div>
        <div><dt>Tasks done</dt><dd>{list(facts.tasks_completed).length}</dd></div>
        <div><dt>Evidence added</dt><dd>{n(facts.evidence_added)}</dd></div>
        {list(facts.waiting_on).length > 0 && <div><dt>Waiting on</dt><dd>{list(facts.waiting_on).join(", ")}</dd></div>}
      </dl>
    );
  }
  if (kind === "project") {
    return (
      <dl className="facts">
        <div><dt>Tasks done</dt><dd>{n(facts.tasks_completed)}</dd></div>
        <div><dt>Open</dt><dd>{n(facts.tasks_open)}</dd></div>
        <div><dt>Overdue</dt><dd>{n(facts.tasks_overdue)}</dd></div>
        <div><dt>Blocked</dt><dd>{n(facts.tasks_blocked)}</dd></div>
        <div><dt>Focus</dt><dd>{formatMinutes(n(facts.focus_minutes))}</dd></div>
        <div><dt>Milestones</dt><dd>{list(facts.milestones_completed).length}</dd></div>
      </dl>
    );
  }
  if (kind === "challenge") {
    return (
      <dl className="facts">
        <div><dt>Days so far</dt><dd>{n(facts.days_elapsed)}</dd></div>
        <div><dt>Checked in</dt><dd>{n(facts.checked_in)}</dd></div>
        <div><dt>Missed</dt><dd>{n(facts.missed)}</dd></div>
        <div><dt>Paused days</dt><dd>{n(facts.days_paused)}</dd></div>
        <div><dt>Milestones</dt><dd>{n(facts.milestones_done)} of {n(facts.milestones_total)}</dd></div>
      </dl>
    );
  }
  const execution = (facts.execution ?? {}) as Record<string, unknown>;
  const direction = (facts.direction ?? {}) as Record<string, unknown>;
  const wellbeing = (facts.wellbeing ?? {}) as Record<string, unknown>;
  const habits = list(wellbeing.habits) as { name: string; percent: number | null; done: number; due: number }[];
  return (
    <div className="facts-block">
      <h4>Execution</h4>
      <dl className="facts">
        <div><dt>Tasks completed</dt><dd>{n(execution.tasks_completed)}</dd></div>
        <div><dt>Postponed</dt><dd>{n(execution.tasks_postponed)}</dd></div>
        <div><dt>Focus</dt><dd>{formatMinutes(n(execution.focus_minutes))}</dd></div>
        <div><dt>Planned vs actual</dt><dd>{formatMinutes(n(execution.planned_minutes))} planned · {formatMinutes(n(execution.actual_minutes_on_planned))} done</dd></div>
        <div><dt>Unplanned focus</dt><dd>{formatMinutes(n(execution.unplanned_focus_minutes))}</dd></div>
      </dl>
      <Titles items={list(execution.tasks_completed_titles)} more={Math.max(0, n(execution.tasks_completed) - list(execution.tasks_completed_titles).length)} />
      {list(execution.repeatedly_postponed).length > 0 && (
        <>
          <p className="eyebrow">Postponed three times or more</p>
          <Titles items={list(execution.repeatedly_postponed)} />
        </>
      )}
      <h4>Direction</h4>
      <dl className="facts">
        <div><dt>Goals completed</dt><dd>{n(direction.goals_completed)}</dd></div>
        <div><dt>Milestones</dt><dd>{n(direction.milestones_completed)}</dd></div>
        <div><dt>Roadmap items</dt><dd>{n(direction.roadmap_items_completed)}</dd></div>
        <div><dt>Competency level-ups</dt><dd>{n(direction.competency_level_ups)}</dd></div>
        <div><dt>Evidence</dt><dd>{n(direction.evidence_added)}</dd></div>
        <div><dt>Achievements</dt><dd>{n(direction.accomplishments)}</dd></div>
      </dl>
      <Titles items={[...list(direction.goals_completed_titles), ...list(direction.milestones_completed_titles)]} />
      <h4>Wellbeing (kept separate)</h4>
      <dl className="facts">
        <div><dt>Exercise</dt><dd>{n(wellbeing.exercise_sessions)} sessions · {formatMinutes(n(wellbeing.exercise_minutes))}</dd></div>
        <div><dt>Sleep</dt><dd>{wellbeing.sleep_average_hours ? `${wellbeing.sleep_average_hours} h average (${n(wellbeing.sleep_nights_logged)} nights)` : "Not logged"}</dd></div>
        <div><dt>Reading</dt><dd>{n(wellbeing.reading_pages)} pages · {formatMinutes(n(wellbeing.reading_minutes))}</dd></div>
      </dl>
      {habits.length > 0 && (
        <ul className="fact-titles">
          {habits.map((habit) => (
            <li key={habit.name}>
              {habit.name}: {habit.done} of {habit.due} ({habit.percent ?? 0}%)
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/**
 * Write or revise a review. New reviews start from the facts the records
 * hold; revisions keep the previous answers in the review's history.
 */
export function ReviewSheet({
  kind,
  subject,
  date,
  review,
  onClose,
  onSaved,
}: {
  kind: ReviewKind;
  subject?: { goal?: string; project?: string; challenge?: string };
  date?: string;
  review?: PeriodReview;
  onClose: () => void;
  onSaved?: (review: PeriodReview) => void;
}) {
  const query = new URLSearchParams({ kind, ...(date ? { date } : {}), ...(subject ?? {}) } as Record<string, string>);
  const prepared = useResource<Prepared>(review ? null : `/reviews/prepare?${query}`);
  const [answers, setAnswers] = useState<ReviewAnswers>(review?.answers ?? {});
  const [rating, setRating] = useState<number | null>(review?.rating ?? null);
  const [assessment, setAssessment] = useState<string>(review?.assessment ?? "");
  const [decision, setDecision] = useState<string>(review?.decision ?? "");
  const form = useSubmit();
  const isPeriod = ["month", "quarter", "half_year", "year"].includes(kind);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const body = { kind, ...subject, period_start: prepared.data?.period_start, answers, rating, assessment, decision };
    const saved = await form.run(
      (key) =>
        review
          ? patch<PeriodReview>(`/reviews/${review.id}`, { answers, rating, assessment, decision })
          : post<PeriodReview>("/reviews", body, { idempotencyKey: key }),
      review ? "Review revised. The earlier answers are kept." : "Review saved",
    );
    if (saved) {
      onSaved?.(saved);
      onClose();
    }
  }

  const existing = prepared.data?.existing;
  const facts = review?.facts ?? prepared.data?.facts;
  const start = review?.period_start ?? prepared.data?.period_start;
  const end = review?.period_end ?? prepared.data?.period_end;

  return (
    <Sheet title={review ? `Revise · ${review.title}` : KIND_LABEL[kind]} onClose={onClose}>
      {!review && prepared.error ? (
        <ErrorState message={prepared.error} onRetry={prepared.reload} />
      ) : !facts ? (
        <Loading label="Gathering the facts" />
      ) : existing && !review ? (
        <div className="form">
          <p>You already wrote this review. Open it to read or revise it.</p>
          <div className="button-row">
            <button type="button" className="button secondary" onClick={onClose}>
              Close
            </button>
            <a className="button" href={`#/reviews/${existing}`} onClick={onClose}>
              Open the review
            </a>
          </div>
        </div>
      ) : (
        <form className="form review-form" onSubmit={submit} noValidate>
          {start && end && (
            <p className="muted">
              {formatDate(start)} – {formatDate(end)}
              {facts && (facts as { complete?: boolean }).complete === false && isPeriod ? " · in progress" : ""}
            </p>
          )}
          {prepared.data?.previous?.change_next && (
            <p className="notice">
              Last time you said: <i>“{prepared.data.previous.change_next}”</i>
            </p>
          )}
          <details className="collapsible" open>
            <summary>What the records say</summary>
            <FactsSummary facts={facts} kind={kind} />
          </details>
          {QUESTIONS.map((question) => (
            <Field key={question.key} label={question.label} optional hint={question.hint}>
              <textarea
                rows={2}
                value={answers[question.key] ?? ""}
                onChange={(e) => setAnswers((current) => ({ ...current, [question.key]: e.target.value }))}
              />
            </Field>
          ))}
          {isPeriod && (
            <fieldset className="field">
              <legend>How did this period feel?</legend>
              <div className="chip-row" role="radiogroup" aria-label="Rating">
                {[1, 2, 3, 4, 5].map((value) => (
                  <button key={value} type="button" role="radio" aria-checked={rating === value} className="chip small" onClick={() => setRating(rating === value ? null : value)}>
                    {value}
                  </button>
                ))}
              </div>
              <small className="hint">1 hard · 5 great. Private, and never part of any score.</small>
            </fieldset>
          )}
          {!isPeriod && kind !== "challenge" && (
            <Field label="Where does it stand?" optional>
              <select value={assessment} onChange={(e) => setAssessment(e.target.value)}>
                <option value="">Not assessed</option>
                {ASSESSMENTS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </Field>
          )}
          {!isPeriod && (
            <Field label="Decision" optional hint="Recorded with the review. Change the status yourself afterwards.">
              <select value={decision} onChange={(e) => setDecision(e.target.value)}>
                <option value="">No decision</option>
                {DECISIONS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <FormActions busy={form.busy} error={form.error} submitLabel={review ? "Save revision" : "Save review"} onCancel={onClose} />
        </form>
      )}
    </Sheet>
  );
}

