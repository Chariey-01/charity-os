import { FormEvent, useState } from "react";

import { useApp } from "../../app/context";
import { Icon } from "../../components/ui";
import { post } from "../../lib/api";
import { useSubmit } from "../../lib/forms";
import { isOpen } from "../../lib/tasks";
import { addDays } from "../../lib/time";
import type { HabitToday, Routine, Task, WeeklyPlan } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { Reflect } from "../profile/ProfileScreen";
import { HabitRow } from "../wellbeing/WellbeingScreen";

type PlanItem = { id: string; task: string; kind: "primary" | "secondary"; position: number; state: string; title_snapshot: string };
type TodayPlan = { plan: { id: string; local_date: string }; items: PlanItem[] };

/**
 * The daily discipline: at most three primary outcomes. The server enforces
 * the limit; this card lets you choose, finish, carry over or drop them,
 * with this week's outcomes alongside for context.
 */
export function PrimaryOutcomes() {
  const app = useApp();
  const plan = useResource<TodayPlan>("/daily-plans/today");
  const tasks = useResource<Task[]>(`/tasks?status=open,done&completed_since=${app.today}`);
  const week = useResource<WeeklyPlan>("/weekly-plans/current");
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const form = useSubmit();
  if (!plan.data || !Array.isArray(plan.data.items) || !plan.data.plan) return null;
  const byId = new Map((tasks.data ?? []).map((task) => [task.id, task]));
  const primary = plan.data.items.filter((item) => item.kind === "primary");
  const planned = new Set(plan.data.items.map((item) => item.task));
  const options = (tasks.data ?? []).filter((task) => isOpen(task) && !planned.has(task.id) && !task.parent);
  const weekly = (Array.isArray(week.data?.outcomes) ? week.data!.outcomes : []).filter((outcome) => outcome.status === "open");

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!choice) return;
    const saved = await form.run(() => post("/daily-plan-items", { plan: plan.data!.plan.id, task: choice, kind: "primary" }), "Added to today's outcomes");
    if (saved) {
      setChoice("");
      plan.reload();
    }
  }
  async function act(run: () => Promise<unknown>, message: string) {
    setBusy(true);
    try {
      await run();
      app.toast(message, "success");
      app.refresh();
      plan.reload();
      tasks.reload();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not update", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel outcomes" aria-labelledby="outcomes-title">
      <div className="group-head">
        <h2 id="outcomes-title" className="panel-title">
          Today's three outcomes
        </h2>
        <small className="muted">{primary.length} of 3</small>
      </div>
      {primary.length === 0 && <p className="hint">What three results would make today a good day? Choose from your open tasks.</p>}
      <ol className="milestone-list">
        {primary.map((item) => {
          const task = byId.get(item.task);
          const done = task?.status === "done";
          return (
            <li key={item.id} className={done ? "done" : ""}>
              <button
                type="button"
                className={`check ${done ? "checked" : ""}`}
                role="checkbox"
                aria-checked={done}
                aria-label={`${done ? "Reopen" : "Complete"} ${item.title_snapshot}`}
                disabled={busy || !task}
                onClick={() =>
                  act(async () => {
                    await post(`/tasks/${item.task}/${done ? "reopen" : "complete"}`);
                    if (!done) app.celebrate(item.title_snapshot, "Outcome achieved");
                  }, done ? "Reopened" : "Done")
                }
              >
                <Icon name="check" size={16} />
              </button>
              <div>
                <button type="button" className="text-button" onClick={() => app.openTask(item.task)}>
                  <b>{task?.title ?? item.title_snapshot}</b>
                </button>
              </div>
              {!done && (
                <span className="row-actions">
                  <button
                    type="button"
                    className="text-button"
                    disabled={busy}
                    onClick={() => act(() => post(`/daily-plan-items/${item.id}/carry-over`, { destination_date: addDays(app.today, 1) }), "Carried to tomorrow. The move is kept in its history.")}
                  >
                    Tomorrow
                  </button>
                  <button type="button" className="text-button" disabled={busy} onClick={() => act(() => post(`/daily-plan-items/${item.id}/remove`, {}), "Removed from today")}>
                    Remove
                  </button>
                </span>
              )}
            </li>
          );
        })}
      </ol>
      {primary.length < 3 && (
        <form className="inline-form" onSubmit={add}>
          <select aria-label="Choose an outcome for today" value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value="">Choose a task…</option>
            {options.map((task) => (
              <option key={task.id} value={task.id}>
                {task.title}
              </option>
            ))}
          </select>
          <button className="button small" disabled={!choice || form.busy || !app.online}>
            Add
          </button>
        </form>
      )}
      {form.error && <p className="form-error" role="alert">{form.error}</p>}
      {weekly.length > 0 && (
        <p className="hint">
          This week: {weekly.map((outcome) => outcome.title).join(" · ")}{" "}
          <a href="#/week" className="text-button">
            Week plan
          </a>
        </p>
      )}
      {week.data && Array.isArray(week.data.outcomes) && week.data.outcomes.length === 0 && (
        <p className="hint">
          <a href="#/week">Set this week's outcomes</a> to guide each day.
        </p>
      )}
    </section>
  );
}

export function HabitsToday() {
  const board = useResource<{ date: string; routines: Routine[]; habits: HabitToday[] }>("/habits/today");
  if (!board.data || !Array.isArray(board.data.habits) || board.data.habits.length === 0) return null;
  const due = board.data.habits.filter((habit) => habit.due_today && habit.status === "active");
  if (due.length === 0) return null;
  const done = due.filter((habit) => habit.done).length;
  return (
    <section className="panel" aria-labelledby="habits-today-title">
      <div className="group-head">
        <h2 id="habits-today-title" className="panel-title">
          Habits today
        </h2>
        <a className="text-button small" href="#/wellbeing/habits">
          {done} of {due.length} · all habits
        </a>
      </div>
      <ul className="habit-list">
        {due.map((habit) => (
          <HabitRow key={habit.id} habit={habit} onChange={board.reload} compact />
        ))}
      </ul>
    </section>
  );
}

type Due = { periods: { kind: string; label: string; period_end: string }[]; goals: { id: string; title: string }[] };

export function ReviewsDue() {
  const app = useApp();
  const due = useResource<Due>("/reviews/due");
  if (!due.data || !Array.isArray(due.data.periods) || !Array.isArray(due.data.goals)) return null;
  const soon = due.data.periods.filter((period) => period.kind === "month" && period.period_end <= addDays(app.today, 2));
  if (!soon.length && !due.data.goals.length) return null;
  return (
    <section className="notice-panel" aria-label="Reviews due">
      <Icon name="review" size={20} />
      <div>
        {soon.map((period) => (
          <p key={period.kind}>
            <a href={`#/reviews/new?kind=${period.kind}`}>{period.label}</a> is ready to write.
          </p>
        ))}
        {due.data.goals.slice(0, 3).map((goal) => (
          <p key={goal.id}>
            Time to review <a href={`#/goals/${goal.id}`}>{goal.title}</a>.
          </p>
        ))}
      </div>
    </section>
  );
}

/** Evening reflection on Today (also opened by the reflection reminder). */
export function ReflectToday({ open }: { open: boolean }) {
  return (
    <details className="panel collapsible" open={open}>
      <summary>
        <span className="panel-title">Reflect on today</span>
      </summary>
      <Reflect />
    </details>
  );
}
