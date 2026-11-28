import { FormEvent, useState } from "react";

import { useApp } from "../../app/context";
import { Field } from "../../components/forms";
import { ErrorState, Icon, Loading, ScreenHead } from "../../components/ui";
import { patch, post } from "../../lib/api";
import { formatMinutes } from "../../lib/format";
import { useSubmit } from "../../lib/forms";
import { addDays } from "../../lib/time";
import type { Goal, Project, WeeklyOutcome, WeeklyPlan } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { formatDate } from "../../lib/when";

type Progress = {
  weekly: { planned: number; completed: number; unplanned_completed: number };
  workstreams: { time: { actual_minutes: number }[] };
};

/**
 * Weekly planning: a focus for the week, the hours available and up to five
 * outcomes, each optionally serving a goal or project. Daily planning then
 * picks up to three outcomes a day; the weekly review looks back at these.
 */
export function WeekScreen() {
  const app = useApp();
  const [date, setDate] = useState(app.today);
  const { data, error, reload } = useResource<WeeklyPlan>(`/weekly-plans/current?date=${date}`);
  const goals = useResource<Goal[]>("/goals?status=active");
  const projects = useResource<Project[]>("/projects?status=active");
  const progress = useResource<Progress>(`/progress?date=${date}`);

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading this week" />;
  const live = data.outcomes.filter((outcome) => outcome.status !== "dropped");
  const isCurrent = data.week_start_date <= app.today && app.today <= (data.week_end_date ?? data.week_start_date);
  const tracked = (progress.data?.workstreams.time ?? []).reduce((sum, row) => sum + row.actual_minutes, 0);

  return (
    <section className="screen" aria-labelledby="week-title">
      <ScreenHead
        eyebrow="Plan · This week"
        title={`Week of ${formatDate(data.week_start_date)}`}
        lead="Decide what this week is for. Up to five outcomes; Today picks the three that matter each day."
        back={{ href: "#/plan", label: "Plan" }}
      />
      <div className="week-nav" role="group" aria-label="Choose week">
        <button type="button" className="icon-button" aria-label="Previous week" onClick={() => setDate(addDays(data.week_start_date, -7))}>
          <Icon name="chevronLeft" />
        </button>
        <span>
          {formatDate(data.week_start_date)} – {formatDate(data.week_end_date ?? addDays(data.week_start_date, 6))}
          {isCurrent && " · this week"}
        </span>
        <button type="button" className="icon-button" aria-label="Next week" onClick={() => setDate(addDays(data.week_start_date, 7))}>
          <Icon name="chevronRight" />
        </button>
      </div>

      <FocusForm plan={data} />

      <section className="panel" aria-labelledby="outcomes-title">
        <div className="group-head">
          <h2 id="outcomes-title">Outcomes</h2>
          <small className="muted">{live.filter((o) => o.status === "done").length} of {live.length} achieved</small>
        </div>
        {data.outcomes.length === 0 && <p className="inline-empty">What would make this week a success? Name up to five outcomes.</p>}
        <ol className="milestone-list">
          {data.outcomes.map((outcome) => (
            <OutcomeRow key={outcome.id} outcome={outcome} />
          ))}
        </ol>
        {live.length < 5 ? (
          <AddOutcome plan={data} goals={goals.data ?? []} projects={projects.data ?? []} />
        ) : (
          <p className="hint">Five outcomes is the limit. Drop one to add another.</p>
        )}
      </section>

      <section className="panel" aria-label="Capacity and progress">
        <h2>Capacity and progress</h2>
        {progress.data ? (
          <dl className="facts">
            <div><dt>Available</dt><dd>{data.capacity_hours ? `${data.capacity_hours} h` : "Not set"}</dd></div>
            <div><dt>Time tracked</dt><dd>{formatMinutes(tracked)}</dd></div>
            <div><dt>Tasks planned</dt><dd>{progress.data.weekly.planned}</dd></div>
            <div><dt>Done</dt><dd>{progress.data.weekly.completed} (+{progress.data.weekly.unplanned_completed} unplanned)</dd></div>
          </dl>
        ) : (
          <Loading label="Loading progress" />
        )}
        {data.capacity_hours && tracked > data.capacity_hours * 60 && (
          <p className="notice">You have already worked more hours than you planned for this week. Protect your rest.</p>
        )}
      </section>

      <div className="chain-foot">
        <a className="chip small" href="#/insights/review">
          <Icon name="review" size={16} /> Weekly review
        </a>
        <a className="chip small" href="#/schedule">
          <Icon name="schedule" size={16} /> Block time
        </a>
        <a className="chip small" href="#/tasks">
          <Icon name="tasks" size={16} /> Tasks
        </a>
      </div>
    </section>
  );
}

function FocusForm({ plan }: { plan: WeeklyPlan }) {
  const [focus, setFocus] = useState(plan.focus);
  const [capacity, setCapacity] = useState(plan.capacity_hours ? String(plan.capacity_hours) : "");
  const [notes, setNotes] = useState(plan.notes);
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    await form.run(
      () => patch(`/weekly-plans/${plan.id}`, { focus, notes, capacity_hours: capacity ? Number(capacity) : null }),
      "Week saved",
    );
  }
  const dirty = focus !== plan.focus || notes !== plan.notes || capacity !== (plan.capacity_hours ? String(plan.capacity_hours) : "");
  return (
    <form className="panel form" onSubmit={submit} noValidate>
      <Field label="This week is for…" optional>
        <input value={focus} onChange={(e) => setFocus(e.target.value)} maxLength={200} placeholder="e.g. Ship the RAG demo and rest on Sunday" />
      </Field>
      <div className="field-row">
        <Field label="Hours available" optional error={form.fields.capacity_hours}>
          <input type="number" min={0} max={168} inputMode="numeric" value={capacity} onChange={(e) => setCapacity(e.target.value)} />
        </Field>
      </div>
      <Field label="Notes" optional>
        <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </Field>
      {form.error && <p className="form-error" role="alert">{form.error}</p>}
      <button className="button small" disabled={!dirty || form.busy}>
        {form.busy ? "Saving…" : "Save"}
      </button>
    </form>
  );
}

function OutcomeRow({ outcome }: { outcome: WeeklyOutcome }) {
  const app = useApp();
  async function set(status: WeeklyOutcome["status"]) {
    try {
      await post(`/weekly-outcomes/${outcome.id}/status`, { status });
      if (status === "done") app.celebrate(outcome.title, "Weekly outcome achieved");
      app.refresh();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not update", "error");
    }
  }
  return (
    <li className={outcome.status === "done" ? "done" : outcome.status === "dropped" ? "dropped" : ""}>
      <button
        type="button"
        className={`check ${outcome.status === "done" ? "checked" : ""}`}
        role="checkbox"
        aria-checked={outcome.status === "done"}
        aria-label={`${outcome.status === "done" ? "Reopen" : "Achieved:"} ${outcome.title}`}
        onClick={() => set(outcome.status === "done" ? "open" : "done")}
        disabled={outcome.status === "dropped"}
      >
        <Icon name="check" size={16} />
      </button>
      <div>
        <b>{outcome.title}</b>
        <small>
          {outcome.goal_title && `Goal: ${outcome.goal_title}`}
          {outcome.project_name && `Project: ${outcome.project_name}`}
          {outcome.status === "dropped" && " · dropped"}
        </small>
      </div>
      {outcome.status === "open" ? (
        <button type="button" className="text-button" onClick={() => set("dropped")}>
          Drop
        </button>
      ) : outcome.status === "dropped" ? (
        <button type="button" className="text-button" onClick={() => set("open")}>
          Restore
        </button>
      ) : null}
    </li>
  );
}

function AddOutcome({ plan, goals, projects }: { plan: WeeklyPlan; goals: Goal[]; projects: Project[] }) {
  const app = useApp();
  const [title, setTitle] = useState("");
  const [link, setLink] = useState("");
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return form.setFields({ title: "Name the outcome." });
    const [type, id] = link.split(":");
    const saved = await form.run(
      () => post(`/weekly-plans/${plan.id}/outcomes`, { title: title.trim(), goal: type === "goal" ? id : null, project: type === "project" ? id : null }),
      "Outcome added",
    );
    if (saved) {
      setTitle("");
      setLink("");
    }
  }
  return (
    <form className="form compact" onSubmit={submit} noValidate>
      <div className="field-row">
        <input aria-label="New weekly outcome" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Add an outcome" maxLength={200} />
        <select aria-label="Serves" value={link} onChange={(e) => setLink(e.target.value)}>
          <option value="">Not linked</option>
          {goals.map((goal) => (
            <option key={goal.id} value={`goal:${goal.id}`}>
              Goal: {goal.title}
            </option>
          ))}
          {projects.map((project) => (
            <option key={project.id} value={`project:${project.id}`}>
              Project: {project.name}
            </option>
          ))}
        </select>
        <button className="button small" disabled={form.busy || !app.online}>
          Add
        </button>
      </div>
      {(form.fields.title || form.error) && <p className="form-error" role="alert">{form.fields.title || form.error}</p>}
    </form>
  );
}
