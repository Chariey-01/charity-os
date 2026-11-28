import { useState } from "react";

import { useApp } from "../../app/context";
import type { Route } from "../../app/router";
import { FactsSummary, ReviewSheet } from "../../components/review";
import { EmptyState, ErrorState, Icon, Loading, ScreenHead } from "../../components/ui";
import { post } from "../../lib/api";
import { KIND_LABEL, QUESTIONS, REVIEW_PERIODS } from "../../lib/reviews";
import type { PeriodReview, ReviewKind } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { formatDate } from "../../lib/when";

type Due = {
  periods: { kind: ReviewKind; period_start: string; period_end: string; label: string }[];
  goals: { id: string; title: string; next_review_date: string }[];
};

const FILTERS: { value: "" | ReviewKind; label: string }[] = [
  { value: "", label: "All" },
  { value: "month", label: "Monthly" },
  { value: "quarter", label: "Quarterly" },
  { value: "half_year", label: "Six-month" },
  { value: "year", label: "Annual" },
  { value: "goal", label: "Goals" },
  { value: "project", label: "Projects" },
  { value: "challenge", label: "Challenges" },
];

export function ReviewsScreen({ route }: { route: Route }) {
  const id = route.path[1];
  if (id && id !== "new") return <ReviewDetail id={id} />;
  return <ReviewList route={route} />;
}

function ReviewList({ route }: { route: Route }) {
  const app = useApp();
  const [filter, setFilter] = useState<"" | ReviewKind>("");
  const startKind = route.path[1] === "new" ? ((route.params.get("kind") as ReviewKind) ?? "month") : null;
  const [writing, setWriting] = useState<{ kind: ReviewKind; date?: string } | null>(startKind ? { kind: startKind } : null);
  const due = useResource<Due>("/reviews/due");
  const { data, error, reload } = useResource<PeriodReview[]>(`/reviews${filter ? `?kind=${filter}` : ""}`);

  return (
    <section className="screen" aria-labelledby="reviews-title">
      <ScreenHead
        eyebrow="Plan · Reviews"
        title="Reviews"
        lead="Step back regularly: what you planned, what happened, what you learnt and what to change. Daily reflections live on Today; weekly reviews in Insights."
        back={{ href: "#/plan", label: "Plan" }}
      />
      {due.data && (due.data.periods.length > 0 || due.data.goals.length > 0) && (
        <section className="panel" aria-labelledby="due-title">
          <h2 id="due-title">Ready to write</h2>
          <ul className="link-list">
            {due.data.periods.map((period) => (
              <li key={period.kind}>
                <button type="button" className="link-row" onClick={() => setWriting({ kind: period.kind, date: period.period_start })}>
                  <Icon name="review" size={18} />
                  <span>{period.label}</span>
                  <small>
                    {formatDate(period.period_start)} – {formatDate(period.period_end)}
                  </small>
                </button>
              </li>
            ))}
            {due.data.goals.map((goal) => (
              <li key={goal.id}>
                <a className="link-row" href={`#/goals/${goal.id}`}>
                  <Icon name="goal" size={18} />
                  <span>{goal.title}</span>
                  <small>Goal review due {formatDate(goal.next_review_date)}</small>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="action-strip">
        {REVIEW_PERIODS.map((kind) => (
          <button key={kind} type="button" className="button small secondary" onClick={() => setWriting({ kind })}>
            {KIND_LABEL[kind]}
          </button>
        ))}
      </div>
      <div className="chip-scroll" aria-label="Show">
        {FILTERS.map((item) => (
          <button key={item.label} type="button" className="chip small" aria-pressed={filter === item.value} onClick={() => setFilter(item.value)}>
            {item.label}
          </button>
        ))}
      </div>
      {error ? (
        <ErrorState message={error} onRetry={reload} />
      ) : !data ? (
        <Loading label="Loading reviews" />
      ) : data.length === 0 ? (
        <EmptyState
          icon="review"
          title="No reviews yet"
          body="Your first monthly review takes about ten minutes. CharityOS gathers the facts; you add the meaning."
          action={
            <button type="button" className="button" onClick={() => setWriting({ kind: "month" })}>
              Review this month
            </button>
          }
        />
      ) : (
        <ul className="card-list">
          {data.map((review) => (
            <li key={review.id}>
              <a className="entity-card" href={`#/reviews/${review.id}`}>
                <span className="eyebrow">
                  {KIND_LABEL[review.kind]} · {formatDate(review.period_start)} – {formatDate(review.period_end)}
                </span>
                <h2>{review.subject_title ?? review.title}</h2>
                {review.answers.change_next && <p className="clamp-2">Next: {review.answers.change_next}</p>}
                <p className="entity-meta">
                  {review.rating && <span>Felt {review.rating}/5</span>}
                  {review.assessment && <span>{review.assessment.replace("_", " ")}</span>}
                  {review.version > 1 && <span>Revised {review.version - 1}×</span>}
                </p>
              </a>
            </li>
          ))}
        </ul>
      )}
      {writing && (
        <ReviewSheet
          kind={writing.kind}
          date={writing.date}
          onClose={() => {
            setWriting(null);
            if (startKind) app.navigate("#/reviews");
          }}
          onSaved={(saved) => app.navigate(`#/reviews/${saved.id}`)}
        />
      )}
    </section>
  );
}

function ReviewDetail({ id }: { id: string }) {
  const app = useApp();
  const { data, error, reload } = useResource<PeriodReview>(`/reviews/${id}`);
  const [revising, setRevising] = useState(false);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading review" />;

  async function recount() {
    try {
      await post(`/reviews/${id}/refresh-facts`);
      app.toast("Facts recounted. The earlier facts are kept in this review's history.", "success");
      reload();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not recount", "error");
    }
  }

  const back = data.goal ? `#/goals/${data.goal}` : data.project ? `#/projects/${data.project}` : "#/reviews";
  return (
    <section className="screen" aria-labelledby="review-title">
      <ScreenHead
        eyebrow={`${KIND_LABEL[data.kind]} · ${formatDate(data.period_start)} – ${formatDate(data.period_end)}`}
        title={data.subject_title ?? data.title}
        back={{ href: back, label: data.goal ? "Goal" : data.project ? "Project" : "Reviews" }}
        action={
          <button type="button" className="button small secondary" onClick={() => setRevising(true)}>
            <Icon name="edit" size={18} /> Revise
          </button>
        }
      />
      <section className="panel">
        <div className="group-head">
          <h2>What the records said</h2>
          <button type="button" className="text-button" onClick={recount}>
            Recount
          </button>
        </div>
        <p className="hint">A snapshot taken when this review was written{data.version > 1 ? " (or last recounted)" : ""}.</p>
        <FactsSummary facts={data.facts} kind={data.kind} />
      </section>
      <section className="panel">
        <h2>Reflection</h2>
        {data.rating && <p className="muted">How it felt: {data.rating}/5</p>}
        {data.assessment && <p className="muted">Assessment: {data.assessment.replace("_", " ")}</p>}
        {data.decision && <p className="muted">Decision: {data.decision.replace("_", " ")}</p>}
        {QUESTIONS.filter((question) => data.answers[question.key]).length === 0 ? (
          <p className="inline-empty">No answers written yet.</p>
        ) : (
          <dl className="answers">
            {QUESTIONS.filter((question) => data.answers[question.key]).map((question) => (
              <div key={question.key}>
                <dt>{question.label}</dt>
                <dd className="prewrap">{data.answers[question.key]}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>
      {data.revisions.length > 0 && (
        <details className="collapsible">
          <summary>Earlier versions ({data.revisions.length})</summary>
          <ol className="history-list">
            {data.revisions.map((revision, index) => (
              <li key={index}>
                <b>Version {String(revision.version ?? index + 1)}</b>
                <span>Replaced {formatDate(String(revision.replaced_at ?? "").slice(0, 10))}</span>
                {revision.answers ? (
                  <p className="muted">
                    {Object.entries(revision.answers as Record<string, string>)
                      .map(([key, value]) => `${QUESTIONS.find((q) => q.key === key)?.label ?? key} ${value}`)
                      .join(" · ")}
                  </p>
                ) : (
                  <p className="muted">Facts recounted</p>
                )}
              </li>
            ))}
          </ol>
        </details>
      )}
      {revising && <ReviewSheet kind={data.kind} review={data} onClose={() => setRevising(false)} onSaved={() => reload()} />}
    </section>
  );
}
