import { FormEvent, useState } from "react";

import { useApp } from "../../app/context";
import { EvidenceForm, EvidenceList } from "../../components/media";
import { Icon } from "../../components/ui";
import { newId, post } from "../../lib/api";
import { formatMinutes } from "../../lib/format";
import { useSubmit } from "../../lib/forms";
import { STATUS_LABEL, isOpen } from "../../lib/tasks";
import { formatTime, instantFrom } from "../../lib/time";
import type { Task, TaskOverview } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { formatDate } from "../../lib/when";

const HISTORY_LABEL: Record<string, string> = {
  planned: "Planned for a day",
  carried_over: "Carried to another day",
  removed: "Taken off a day's plan",
  completed: "Completed",
  skipped: "Cancelled",
  reopened: "Reopened",
  status_changed: "Status changed",
  archived: "Archived",
  restored: "Restored",
  due_changed: "Due date changed",
};

/**
 * Everything about one task beyond its fields: subtasks, what it waits for,
 * time tracked (live and logged afterwards), evidence, the other occurrences
 * of a repeating task, and its history.
 */
export function TaskWorkspace({ task }: { task: Task }) {
  const app = useApp();
  const { data, reload } = useResource<TaskOverview>(`/tasks/${task.id}/overview`);
  const [panel, setPanel] = useState<null | "log" | "evidence">(null);
  if (!data || !data.time || !Array.isArray(data.subtasks)) return null;
  const tracked = Math.round(data.time.tracked_seconds / 60);

  return (
    <div className="task-workspace">
      {data.parent && (
        <p className="hint">
          Subtask of{" "}
          <button type="button" className="text-button" onClick={() => app.openTask(data.parent!.id)}>
            {data.parent.title}
          </button>
        </p>
      )}
      {!data.parent && <Subtasks task={task} subtasks={data.subtasks} onChange={reload} />}
      <Dependencies task={task} overview={data} onChange={reload} />

      <section className="action-group" aria-labelledby={`time-${task.id}`}>
        <div className="group-head">
          <h4 className="group-title" id={`time-${task.id}`}>
            Time
          </h4>
          {panel !== "log" && (
            <button type="button" className="text-button" onClick={() => setPanel("log")}>
              Log time afterwards
            </button>
          )}
        </div>
        <p className="muted small">
          {tracked ? `${formatMinutes(tracked)} tracked in ${data.time.sessions} session${data.time.sessions === 1 ? "" : "s"}` : "No time tracked yet"}
          {data.time.estimated_minutes ? ` · estimated ${formatMinutes(data.time.estimated_minutes)}` : ""}
          {data.time.estimated_minutes && tracked ? ` (${Math.round((100 * tracked) / data.time.estimated_minutes)}% of estimate)` : ""}
        </p>
        {panel === "log" && <LogTimeForm task={task} onDone={() => (setPanel(null), reload())} onCancel={() => setPanel(null)} />}
        {data.sessions.length > 0 && (
          <ul className="history-list compact">
            {data.sessions.slice(0, 8).map((session) => (
              <li key={session.id}>
                <b>{formatDate(session.started_at.slice(0, 10))}</b>
                <span>
                  {formatTime(session.started_at, app.user.timezone)} · {formatMinutes(Math.round((session.duration_seconds ?? 0) / 60))}
                </span>
                {session.outcome && <p>{session.outcome}</p>}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="action-group" aria-labelledby={`evidence-${task.id}`}>
        <div className="group-head">
          <h4 className="group-title" id={`evidence-${task.id}`}>
            Evidence
          </h4>
          {panel !== "evidence" && (
            <button type="button" className="text-button" onClick={() => setPanel("evidence")}>
              Add
            </button>
          )}
        </div>
        {panel === "evidence" && <EvidenceForm parent={{ task: task.id }} onSaved={() => (setPanel(null), reload())} onCancel={() => setPanel(null)} />}
        <EvidenceList items={data.evidence} empty="Proof of the work: a note, link, photo or document." />
      </section>

      {data.series.length > 1 && (
        <details className="collapsible">
          <summary>
            <Icon name="repeat" size={16} /> Every occurrence ({data.series.length})
          </summary>
          <ol className="history-list compact">
            {data.series.map((row) => (
              <li key={row.id}>
                <b>#{row.occurrence}</b>
                <span>
                  {row.due_date ? formatDate(row.due_date) : "No date"} · {row.archived_at ? "Archived" : STATUS_LABEL[row.status] ?? row.status}
                </span>
              </li>
            ))}
          </ol>
        </details>
      )}

      {data.history.length > 0 && (
        <details className="collapsible">
          <summary>History ({data.history.length})</summary>
          <ol className="history-list compact">
            {data.history.map((event) => (
              <li key={event.id}>
                <b>{HISTORY_LABEL[event.kind] ?? event.kind}</b>
                <span>{formatDate(event.created_at.slice(0, 10))}</span>
                {typeof event.snapshot.from === "string" && typeof event.snapshot.to === "string" && (
                  <p className="muted">
                    {event.snapshot.from} → {event.snapshot.to}
                  </p>
                )}
              </li>
            ))}
          </ol>
        </details>
      )}
    </div>
  );
}

function Subtasks({ task, subtasks, onChange }: { task: Task; subtasks: Task[]; onChange: () => void }) {
  const app = useApp();
  const [title, setTitle] = useState("");
  const form = useSubmit();

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    const saved = await form.run((key) => post("/tasks", { title: title.trim(), parent: task.id }, { idempotencyKey: key }));
    if (saved) {
      setTitle("");
      onChange();
    }
  }
  async function toggle(sub: Task) {
    try {
      await post(`/tasks/${sub.id}/${isOpen(sub) ? "complete" : "reopen"}`);
      app.refresh();
      onChange();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not update", "error");
    }
  }
  const done = subtasks.filter((sub) => sub.status === "done").length;
  return (
    <section className="action-group" aria-labelledby={`subtasks-${task.id}`}>
      <h4 className="group-title" id={`subtasks-${task.id}`}>
        <Icon name="layers" size={16} /> Subtasks {subtasks.length > 0 && <small className="muted">{done} of {subtasks.length} done</small>}
      </h4>
      {subtasks.length > 0 && (
        <ul className="checklist-items">
          {subtasks.map((sub) => (
            <li key={sub.id} className={`check-row ${sub.status === "done" ? "done" : ""}`}>
              <button
                type="button"
                className={`check ${sub.status === "done" ? "checked" : ""}`}
                role="checkbox"
                aria-checked={sub.status === "done"}
                aria-label={`${sub.status === "done" ? "Reopen" : "Complete"} ${sub.title}`}
                onClick={() => toggle(sub)}
              >
                <Icon name="check" size={14} />
              </button>
              <button type="button" className="text-button" onClick={() => app.openTask(sub.id)}>
                {sub.title}
              </button>
              <small className="muted">{STATUS_LABEL[sub.status] ?? sub.status}</small>
            </li>
          ))}
        </ul>
      )}
      <form className="inline-form" onSubmit={add}>
        <input aria-label="New subtask" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Add a subtask" maxLength={200} />
        <button className="button small" disabled={!title.trim() || form.busy || !app.online}>
          Add
        </button>
      </form>
      {form.error && <p className="form-error" role="alert">{form.error}</p>}
    </section>
  );
}

function Dependencies({ task, overview, onChange }: { task: Task; overview: TaskOverview; onChange: () => void }) {
  const app = useApp();
  const [adding, setAdding] = useState(false);
  const candidates = useResource<Task[]>(adding ? "/tasks?status=open" : null);
  const [choice, setChoice] = useState("");
  const form = useSubmit();
  const options = (candidates.data ?? []).filter(
    (other) => other.id !== task.id && !overview.waits_for.some((dep) => dep.id === other.id),
  );

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!choice) return;
    const saved = await form.run(() => post(`/tasks/${task.id}/dependencies`, { blocked_by: choice }), "Dependency added");
    if (saved) {
      setChoice("");
      setAdding(false);
      onChange();
    }
  }
  async function remove(id: string) {
    try {
      await post(`/tasks/${task.id}/dependencies`, { blocked_by: id, remove: true });
      onChange();
      app.refresh();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not remove", "error");
    }
  }
  const openWaits = overview.waits_for.filter((dep) => !["done", "cancelled"].includes(dep.status) && !dep.archived);
  return (
    <section className="action-group" aria-labelledby={`deps-${task.id}`}>
      <div className="group-head">
        <h4 className="group-title" id={`deps-${task.id}`}>
          Waits for
        </h4>
        {!adding && (
          <button type="button" className="text-button" onClick={() => setAdding(true)}>
            Add
          </button>
        )}
      </div>
      {overview.waits_for.length === 0 && !adding && <p className="inline-empty">Nothing. Add a task this one cannot start or finish without.</p>}
      {overview.waits_for.length > 0 && (
        <ul className="link-list">
          {overview.waits_for.map((dep) => (
            <li key={dep.id} className="link-row">
              <button type="button" className="text-button" onClick={() => app.openTask(dep.id)}>
                {dep.title}
              </button>
              <small>{STATUS_LABEL[dep.status] ?? dep.status}</small>
              <button type="button" className="text-button" onClick={() => remove(dep.id)} aria-label={`Stop waiting for ${dep.title}`}>
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      {openWaits.length > 0 && <p className="notice">Still waiting on {openWaits.length} open task{openWaits.length === 1 ? "" : "s"}.</p>}
      {overview.blocks.length > 0 && (
        <p className="muted small">Other tasks waiting on this one: {overview.blocks.map((dep) => dep.title).join(", ")}</p>
      )}
      {adding && (
        <form className="inline-form" onSubmit={add}>
          <select aria-label="Task this waits for" value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value="">Choose an open task…</option>
            {options.map((other) => (
              <option key={other.id} value={other.id}>
                {other.title}
              </option>
            ))}
          </select>
          <button className="button small" disabled={!choice || form.busy}>
            Add
          </button>
          <button type="button" className="button small secondary" onClick={() => setAdding(false)}>
            Cancel
          </button>
        </form>
      )}
      {form.error && <p className="form-error" role="alert">{form.error}</p>}
    </section>
  );
}

function LogTimeForm({ task, onDone, onCancel }: { task: Task; onDone: () => void; onCancel: () => void }) {
  const app = useApp();
  const [date, setDate] = useState(app.today);
  const [start, setStart] = useState("09:00");
  const [minutes, setMinutes] = useState("30");
  const [area, setArea] = useState(task.area ?? "");
  const [outcome, setOutcome] = useState("");
  const [id] = useState(newId);
  const form = useSubmit();

  async function submit(event: FormEvent) {
    event.preventDefault();
    const length = Number(minutes);
    if (!length || length <= 0) return form.setFields({ minutes: "How many minutes did you work?" });
    if (!area) return form.setFields({ area: "Choose the workstream this time belongs to." });
    const started = new Date(instantFrom(date, start, app.user.timezone));
    const ended = new Date(started.getTime() + length * 60_000);
    const saved = await form.run(
      () =>
        post("/sessions/log", {
          id,
          task: task.id,
          area,
          started_at: started.toISOString(),
          ended_at: ended.toISOString(),
          outcome,
        }),
      "Time logged. It is marked as logged afterwards in its history.",
    );
    if (saved) onDone();
  }

  return (
    <form className="form compact" onSubmit={submit} noValidate>
      <div className="field-row three">
        <label className="field">
          <span>Day</span>
          <input type="date" max={app.today} value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className="field">
          <span>Started</span>
          <input type="time" value={start} onChange={(e) => setStart(e.target.value)} />
        </label>
        <label className="field">
          <span>Minutes</span>
          <input type="number" min={1} max={1440} inputMode="numeric" value={minutes} onChange={(e) => setMinutes(e.target.value)} aria-invalid={Boolean(form.fields.minutes)} />
        </label>
      </div>
      {form.fields.minutes && <small className="form-error">{form.fields.minutes}</small>}
      {!task.area && (
        <label className="field">
          <span>Workstream</span>
          <select value={area} onChange={(e) => setArea(e.target.value)}>
            <option value="">Choose…</option>
            {app.areas.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
          {form.fields.area && <small className="form-error">{form.fields.area}</small>}
        </label>
      )}
      <label className="field">
        <span>
          What got done <small className="optional">optional</small>
        </span>
        <input value={outcome} onChange={(e) => setOutcome(e.target.value)} />
      </label>
      {(form.error || form.fields.started_at || form.fields.ended_at) && (
        <p className="form-error" role="alert">
          {form.fields.started_at || form.fields.ended_at || form.error}
        </p>
      )}
      <div className="button-row">
        <button type="button" className="button secondary small" onClick={onCancel}>
          Cancel
        </button>
        <button className="button small" disabled={form.busy || !app.online}>
          {form.busy ? "Saving…" : "Log time"}
        </button>
      </div>
    </form>
  );
}
