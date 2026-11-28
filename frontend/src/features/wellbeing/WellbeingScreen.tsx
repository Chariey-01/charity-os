import { FormEvent, useState } from "react";

import { useApp } from "../../app/context";
import type { Route } from "../../app/router";
import { Field, FormActions } from "../../components/forms";
import { EmptyState, ErrorState, Icon, Loading, Meter, ScreenHead, Segmented, Sheet } from "../../components/ui";
import { patch, post } from "../../lib/api";
import { useSubmit } from "../../lib/forms";
import { WEEKDAY_SHORT } from "../../lib/labels";
import type { Habit, HabitToday, ReadingItem, ReadingLog, Routine } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { formatDate } from "../../lib/when";
import { HealthLog } from "../profile/ProfileScreen";

type Tab = "habits" | "health" | "reading";
const TIME_LABEL: Record<Routine["time_of_day"], string> = { morning: "Morning", midday: "Midday", evening: "Evening", anytime: "Any time" };

export function WellbeingScreen({ route }: { route: Route }) {
  const app = useApp();
  if (route.path[1] === "habits" && route.path[2]) return <HabitHistory id={route.path[2]} />;
  const tab = (["habits", "health", "reading"].includes(route.path[1] ?? "") ? route.path[1] : "habits") as Tab;
  return (
    <section className="screen" aria-labelledby="wellbeing-title">
      <ScreenHead
        eyebrow="Me · Health and habits"
        title="Health and habits"
        lead="Habits, routines, sleep, exercise, food and reading. Kept apart from productivity and never turned into a score."
        back={{ href: "#/me", label: "Me" }}
      />
      <Segmented
        label="Section"
        value={tab}
        options={[
          { value: "habits", label: "Habits" },
          { value: "health", label: "Health log" },
          { value: "reading", label: "Reading" },
        ]}
        onChange={(value) => app.navigate(`#/wellbeing/${value}`)}
      />
      {tab === "habits" && <Habits />}
      {tab === "health" && (
        <>
          <HealthLog />
          <a className="chip small" href="#/insights">
            <Icon name="insights" size={16} /> Health history in Insights
          </a>
        </>
      )}
      {tab === "reading" && <Reading />}
    </section>
  );
}

// --- Habits ---------------------------------------------------------------------------

type Board = { date: string; routines: Routine[]; habits: HabitToday[] };

function Habits() {
  const { data, error, reload } = useResource<Board>("/habits/today");
  const [sheet, setSheet] = useState<null | "habit" | "routine">(null);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading habits" />;
  const groups = [
    ...data.routines.map((routine) => ({ key: routine.id, title: `${routine.name} · ${TIME_LABEL[routine.time_of_day]}`, items: data.habits.filter((h) => h.routine === routine.id) })),
    { key: "none", title: data.routines.length ? "Other habits" : "Habits", items: data.habits.filter((h) => !h.routine) },
  ].filter((group) => group.items.length);
  return (
    <>
      <div className="action-strip">
        <button type="button" className="button small" onClick={() => setSheet("habit")}>
          <Icon name="plus" size={18} /> New habit
        </button>
        <button type="button" className="button small secondary" onClick={() => setSheet("routine")}>
          <Icon name="layers" size={18} /> New routine
        </button>
      </div>
      {data.habits.length === 0 ? (
        <EmptyState
          icon="heart"
          title="No habits yet"
          body="Track what you want to do consistently: a morning routine, reading, exercise, water. Days you pause never count as missed."
          action={
            <button type="button" className="button" onClick={() => setSheet("habit")}>
              Add your first habit
            </button>
          }
        />
      ) : (
        groups.map((group) => (
          <section key={group.key} className="panel" aria-label={group.title}>
            <h2 className="panel-title">{group.title}</h2>
            <ul className="habit-list">
              {group.items.map((habit) => (
                <HabitRow key={habit.id} habit={habit} onChange={reload} />
              ))}
            </ul>
          </section>
        ))
      )}
      {sheet === "habit" && <HabitSheet routines={data.routines} onClose={() => (setSheet(null), reload())} />}
      {sheet === "routine" && <RoutineSheet onClose={() => (setSheet(null), reload())} />}
    </>
  );
}

export function HabitRow({ habit, onChange, compact = false }: { habit: HabitToday; onChange: () => void; compact?: boolean }) {
  const app = useApp();
  const [value, setValue] = useState(habit.value && habit.measure !== "check" ? String(Number(habit.value)) : "");
  const [busy, setBusy] = useState(false);
  async function log(amount: number | null) {
    setBusy(true);
    try {
      await post(`/habits/${habit.id}/log`, { local_date: app.today, value: amount });
      onChange();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not save", "error");
    } finally {
      setBusy(false);
    }
  }
  const consistency = habit.consistency_30d;
  const rule =
    habit.cadence === "daily" ? "Every day" : habit.cadence === "weekly" ? `${habit.times_per_week}× a week` : habit.weekdays.map((d) => WEEKDAY_SHORT[d - 1]).join(" ");
  return (
    <li className={`habit-row ${habit.done ? "done" : ""} ${habit.status === "paused" ? "paused" : ""}`}>
      {habit.measure === "check" ? (
        <button
          type="button"
          className={`check ${habit.done ? "checked" : ""}`}
          role="checkbox"
          aria-checked={habit.done}
          aria-label={`${habit.name}: ${habit.done ? "done today, tap to undo" : "mark done today"}`}
          disabled={busy || habit.status === "paused"}
          onClick={() => log(habit.done ? 0 : 1)}
        >
          <Icon name="check" size={16} />
        </button>
      ) : (
        <form
          className="habit-amount"
          onSubmit={(event) => {
            event.preventDefault();
            log(value === "" ? 0 : Number(value));
          }}
        >
          <input
            type="number"
            min={0}
            inputMode="decimal"
            aria-label={`${habit.name} today (${habit.unit || habit.measure})`}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            disabled={habit.status === "paused"}
          />
          <button className="button small secondary" disabled={busy}>
            Save
          </button>
        </form>
      )}
      <div className="habit-main">
        <a href={`#/wellbeing/habits/${habit.id}`}>
          <b>{habit.name}</b>
        </a>
        <small className="muted">
          {habit.status === "paused" ? "Paused" : rule}
          {habit.measure !== "check" && ` · target ${Number(habit.target_value)} ${habit.unit}`}
          {!habit.due_today && habit.status === "active" && " · not due today"}
        </small>
        {!compact && (
          <ol className="week-dots" aria-label="Last 7 days">
            {habit.week.map((day) => (
              <li key={day.date} className={day.done ? "done" : day.due ? "missed" : "off"} title={`${formatDate(day.date)}: ${day.done ? "done" : day.due ? "not done" : "not due"}`}>
                <span className="sr-only">
                  {formatDate(day.date)}: {day.done ? "done" : day.due ? "not done" : "not due"}
                </span>
              </li>
            ))}
          </ol>
        )}
      </div>
      <span className="habit-stats">
        {consistency.percent !== null ? <b>{consistency.percent}%</b> : <b>–</b>}
        <small>30 days</small>
        {habit.streak !== null && habit.streak > 0 && <small className="streak">{habit.streak} in a row</small>}
      </span>
    </li>
  );
}

function HabitSheet({ routines, habit, onClose }: { routines: Routine[]; habit?: Habit; onClose: () => void }) {
  const app = useApp();
  const [draft, setDraft] = useState({
    name: habit?.name ?? "",
    description: habit?.description ?? "",
    routine: habit?.routine ?? "",
    area: habit?.area ?? "",
    cadence: habit?.cadence ?? ("daily" as Habit["cadence"]),
    weekdays: habit?.weekdays ?? [1, 2, 3, 4, 5],
    times_per_week: String(habit?.times_per_week ?? 3),
    measure: habit?.measure ?? ("check" as Habit["measure"]),
    target_value: habit?.target_value ? String(Number(habit.target_value)) : "",
    unit: habit?.unit ?? "",
    start_date: habit?.start_date ?? app.today,
  });
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft.name.trim()) return form.setFields({ name: "Name the habit." });
    const body = {
      ...draft,
      name: draft.name.trim(),
      routine: draft.routine || null,
      area: draft.area || null,
      weekdays: draft.cadence === "weekdays" ? draft.weekdays : [],
      times_per_week: draft.cadence === "weekly" ? Number(draft.times_per_week) : null,
      target_value: draft.measure === "check" ? null : draft.target_value || null,
    };
    const saved = await form.run((key) => (habit ? patch(`/habits/${habit.id}`, body) : post("/habits", body, { idempotencyKey: key })), habit ? "Habit saved" : "Habit added");
    if (saved) onClose();
  }
  return (
    <Sheet title={habit ? "Edit habit" : "New habit"} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <Field label="Habit" error={form.fields.name}>
          <input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} maxLength={80} placeholder="e.g. Read 20 pages" />
        </Field>
        <fieldset className="field">
          <legend>How often</legend>
          <div className="chip-row" role="radiogroup" aria-label="How often">
            {(["daily", "weekdays", "weekly"] as const).map((value) => (
              <button key={value} type="button" role="radio" aria-checked={draft.cadence === value} className="chip small" onClick={() => setDraft({ ...draft, cadence: value })}>
                {value === "daily" ? "Every day" : value === "weekdays" ? "Chosen days" : "Times a week"}
              </button>
            ))}
          </div>
          {draft.cadence === "weekdays" && (
            <div className="chip-row" role="group" aria-label="Days">
              {WEEKDAY_SHORT.map((label, index) => {
                const day = index + 1;
                const on = draft.weekdays.includes(day);
                return (
                  <button key={label} type="button" className="chip small" aria-pressed={on} onClick={() => setDraft({ ...draft, weekdays: on ? draft.weekdays.filter((d) => d !== day) : [...draft.weekdays, day] })}>
                    {label}
                  </button>
                );
              })}
            </div>
          )}
          {draft.cadence === "weekly" && (
            <label className="field">
              <span>Days a week</span>
              <input type="number" min={1} max={7} value={draft.times_per_week} onChange={(e) => setDraft({ ...draft, times_per_week: e.target.value })} />
            </label>
          )}
          {(form.fields.weekdays || form.fields.times_per_week) && <small className="form-error">{form.fields.weekdays || form.fields.times_per_week}</small>}
        </fieldset>
        <fieldset className="field">
          <legend>What counts as done</legend>
          <div className="chip-row" role="radiogroup" aria-label="Measure">
            {(["check", "count", "minutes"] as const).map((value) => (
              <button key={value} type="button" role="radio" aria-checked={draft.measure === value} className="chip small" onClick={() => setDraft({ ...draft, measure: value })}>
                {value === "check" ? "Done or not" : value === "count" ? "An amount" : "Minutes"}
              </button>
            ))}
          </div>
          {draft.measure !== "check" && (
            <div className="field-row">
              <label className="field">
                <span>Daily target</span>
                <input type="number" min={0} inputMode="decimal" value={draft.target_value} onChange={(e) => setDraft({ ...draft, target_value: e.target.value })} aria-invalid={Boolean(form.fields.target_value)} />
              </label>
              {draft.measure === "count" && (
                <label className="field">
                  <span>Unit</span>
                  <input value={draft.unit} onChange={(e) => setDraft({ ...draft, unit: e.target.value })} maxLength={30} placeholder="pages, glasses" />
                </label>
              )}
            </div>
          )}
          {form.fields.target_value && <small className="form-error">{form.fields.target_value}</small>}
        </fieldset>
        <div className="field-row">
          <Field label="Routine" optional>
            <select value={draft.routine} onChange={(e) => setDraft({ ...draft, routine: e.target.value })}>
              <option value="">None</option>
              {routines.map((routine) => (
                <option key={routine.id} value={routine.id}>
                  {routine.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Starts">
            <input type="date" value={draft.start_date} onChange={(e) => setDraft({ ...draft, start_date: e.target.value })} />
          </Field>
        </div>
        <FormActions busy={form.busy} error={form.error} submitLabel={habit ? "Save" : "Add habit"} onCancel={onClose} />
      </form>
    </Sheet>
  );
}

function RoutineSheet({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState("");
  const [time, setTime] = useState<Routine["time_of_day"]>("morning");
  const [description, setDescription] = useState("");
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return form.setFields({ name: "Name the routine." });
    const saved = await form.run((key) => post("/routines", { name: name.trim(), time_of_day: time, description }, { idempotencyKey: key }), "Routine added");
    if (saved) onClose();
  }
  return (
    <Sheet title="New routine" onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <p className="muted">A routine groups habits you do together, such as a morning routine. Add habits to it when you create or edit them.</p>
        <Field label="Name" error={form.fields.name}>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} placeholder="Morning routine" />
        </Field>
        <Field label="When">
          <select value={time} onChange={(e) => setTime(e.target.value as Routine["time_of_day"])}>
            {(Object.keys(TIME_LABEL) as Routine["time_of_day"][]).map((value) => (
              <option key={value} value={value}>
                {TIME_LABEL[value]}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Notes" optional>
          <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <FormActions busy={form.busy} error={form.error} submitLabel="Add routine" onCancel={onClose} />
      </form>
    </Sheet>
  );
}

type HabitHistoryData = {
  habit: Habit;
  logs: { date: string; value: string }[];
  months: { month: string; due: number; done: number; percent: number | null }[];
  best_streak: number | null;
};

function HabitHistory({ id }: { id: string }) {
  const app = useApp();
  const { data, error, reload } = useResource<HabitHistoryData>(`/habits/${id}/history`);
  const routines = useResource<Routine[]>("/routines");
  const [editing, setEditing] = useState(false);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading habit" />;
  const { habit } = data;
  async function act(path: string, message: string) {
    try {
      await post(`/habits/${id}/${path}`);
      app.toast(message, "success");
      reload();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not update", "error");
    }
  }
  return (
    <section className="screen" aria-labelledby="habit-title">
      <ScreenHead eyebrow={`Habit · ${habit.status === "paused" ? "paused" : "active"}`} title={habit.name} lead={habit.description || undefined} back={{ href: "#/wellbeing/habits", label: "Habits" }} />
      <div className="action-strip">
        <button type="button" className="button small secondary" onClick={() => setEditing(true)}>
          <Icon name="edit" size={18} /> Edit
        </button>
        {habit.status === "active" ? (
          <button type="button" className="button small secondary" onClick={() => act("pause", "Paused. Paused days never count as missed.")}>
            Pause
          </button>
        ) : (
          <button type="button" className="button small" onClick={() => act("resume", "Resumed")}>
            Resume
          </button>
        )}
        {habit.archived_at ? (
          <button type="button" className="button small secondary" onClick={() => act("restore", "Restored")}>
            Restore
          </button>
        ) : (
          <button type="button" className="button small secondary" onClick={() => window.confirm("Archive this habit? Its history is kept.") && act("archive", "Archived")}>
            <Icon name="archive" size={18} /> Archive
          </button>
        )}
      </div>
      <section className="panel">
        <h2>Consistency by month</h2>
        {data.best_streak !== null && app.prefs.show_streaks && <p className="muted">Best run: {data.best_streak} days in a row</p>}
        {data.months.length === 0 ? (
          <p className="inline-empty">No months yet.</p>
        ) : (
          <ul className="bars-list">
            {data.months
              .slice()
              .reverse()
              .map((month) => (
                <li key={month.month}>
                  <span>{formatDate(month.month).replace(/ 1(?=,| |$)/, "")}</span>
                  <Meter value={month.done} max={Math.max(month.due, 1)} label={`${month.done} of ${month.due}`} />
                  <small>{month.percent === null ? "–" : `${month.percent}%`}</small>
                </li>
              ))}
          </ul>
        )}
      </section>
      {habit.pauses.length > 0 && (
        <section className="panel">
          <h2>Pauses</h2>
          <ul className="history-list">
            {habit.pauses.map((pause, index) => (
              <li key={index}>
                {formatDate(pause.from)} – {pause.to ? formatDate(pause.to) : "now"}
              </li>
            ))}
          </ul>
        </section>
      )}
      <section className="panel">
        <h2>Logged days</h2>
        {data.logs.length === 0 ? (
          <p className="inline-empty">Nothing logged yet.</p>
        ) : (
          <ul className="history-list compact">
            {data.logs.slice(0, 60).map((log) => (
              <li key={log.date}>
                <b>{formatDate(log.date)}</b>
                <span>{habit.measure === "check" ? (Number(log.value) > 0 ? "Done" : "Not done") : `${Number(log.value)} ${habit.unit}`}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      {editing && <HabitSheet habit={habit} routines={routines.data ?? []} onClose={() => (setEditing(false), reload())} />}
    </section>
  );
}

// --- Reading ---------------------------------------------------------------------------

const READING_STATUS: Record<ReadingItem["status"], string> = { reading: "Reading now", want: "Want to read", finished: "Finished", abandoned: "Stopped" };

function Reading() {
  const { data, error, reload } = useResource<ReadingItem[]>("/reading");
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState<ReadingItem | null>(null);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading reading" />;
  return (
    <>
      <div className="action-strip">
        <button type="button" className="button small" onClick={() => setAdding(true)}>
          <Icon name="plus" size={18} /> Add something to read
        </button>
      </div>
      {data.length === 0 ? (
        <EmptyState icon="book" title="Nothing on your list" body="Books, papers, courses and articles. Log pages or minutes as you go; finished items join My Journey." />
      ) : (
        (Object.keys(READING_STATUS) as ReadingItem["status"][]).map((status) => {
          const items = data.filter((item) => item.status === status);
          if (!items.length) return null;
          return (
            <section key={status} aria-label={READING_STATUS[status]}>
              <h2 className="section-title">{READING_STATUS[status]}</h2>
              <ul className="card-list">
                {items.map((item) => (
                  <li key={item.id}>
                    <button type="button" className="entity-card" onClick={() => setOpen(item)}>
                      <span className="eyebrow">
                        {item.kind}
                        {item.author && ` · ${item.author}`}
                      </span>
                      <h2>{item.title}</h2>
                      {item.total_pages ? <Meter value={item.current_page} max={item.total_pages} label={`Page ${item.current_page} of ${item.total_pages}`} /> : null}
                      <p className="entity-meta">
                        {item.total_pages ? <span>Page {item.current_page} of {item.total_pages}</span> : null}
                        {item.finished_on && <span>Finished {formatDate(item.finished_on)}</span>}
                        {item.rating && <span>{item.rating}/5</span>}
                      </p>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          );
        })
      )}
      {adding && <ReadingSheet onClose={() => (setAdding(false), reload())} />}
      {open && <ReadingDetail item={open} onClose={() => (setOpen(null), reload())} />}
    </>
  );
}

function ReadingSheet({ onClose }: { onClose: () => void }) {
  const [draft, setDraft] = useState({ title: "", author: "", kind: "book", total_pages: "", url: "" });
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft.title.trim()) return form.setFields({ title: "Add a title." });
    const saved = await form.run(
      (key) => post("/reading", { ...draft, title: draft.title.trim(), total_pages: draft.total_pages ? Number(draft.total_pages) : null }, { idempotencyKey: key }),
      "Added to your reading",
    );
    if (saved) onClose();
  }
  return (
    <Sheet title="Add to reading" onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <Field label="Title" error={form.fields.title}>
          <input value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} maxLength={200} />
        </Field>
        <div className="field-row">
          <Field label="Author" optional>
            <input value={draft.author} onChange={(e) => setDraft({ ...draft, author: e.target.value })} />
          </Field>
          <Field label="Kind">
            <select value={draft.kind} onChange={(e) => setDraft({ ...draft, kind: e.target.value })}>
              {["book", "article", "paper", "course", "video", "podcast"].map((kind) => (
                <option key={kind} value={kind}>
                  {kind}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="field-row">
          <Field label="Pages" optional>
            <input type="number" min={1} value={draft.total_pages} onChange={(e) => setDraft({ ...draft, total_pages: e.target.value })} />
          </Field>
          <Field label="Link" optional error={form.fields.url}>
            <input type="url" inputMode="url" value={draft.url} onChange={(e) => setDraft({ ...draft, url: e.target.value })} placeholder="https://…" />
          </Field>
        </div>
        <FormActions busy={form.busy} error={form.error} submitLabel="Add" onCancel={onClose} />
      </form>
    </Sheet>
  );
}

function ReadingDetail({ item, onClose }: { item: ReadingItem; onClose: () => void }) {
  const app = useApp();
  const logs = useResource<{ item: ReadingItem; logs: ReadingLog[] }>(`/reading/${item.id}/logs`);
  const current = logs.data?.item ?? item;
  const [toPage, setToPage] = useState("");
  const [minutes, setMinutes] = useState("");
  const [note, setNote] = useState("");
  const [rating, setRating] = useState(current.rating ?? 0);
  const [takeaways, setTakeaways] = useState(current.takeaways);
  const form = useSubmit();
  async function log(event: FormEvent) {
    event.preventDefault();
    const saved = await form.run(
      () => post(`/reading/${item.id}/logs`, { to_page: toPage ? Number(toPage) : null, minutes: minutes ? Number(minutes) : 0, note }),
      "Reading logged",
    );
    if (saved) {
      setToPage("");
      setMinutes("");
      setNote("");
      logs.reload();
    }
  }
  async function status(value: ReadingItem["status"]) {
    const saved = await form.run(
      () => post(`/reading/${item.id}/status`, { status: value, rating: rating || null, takeaways }),
      value === "finished" ? "Finished. Added to My Journey." : "Updated",
    );
    if (saved && value === "finished") app.celebrate(item.title, "Finished reading");
    if (saved) logs.reload();
  }
  return (
    <Sheet title={current.title} onClose={onClose}>
      <div className="form">
        <p className="muted">
          {current.author && `${current.author} · `}
          {READING_STATUS[current.status]}
          {current.total_pages ? ` · page ${current.current_page} of ${current.total_pages}` : ""}
        </p>
        {current.status !== "finished" && (
          <form className="form compact" onSubmit={log} noValidate>
            <div className="field-row three">
              <label className="field">
                <span>Now on page</span>
                <input type="number" min={0} max={current.total_pages ?? undefined} value={toPage} onChange={(e) => setToPage(e.target.value)} />
              </label>
              <label className="field">
                <span>Minutes</span>
                <input type="number" min={0} max={1440} value={minutes} onChange={(e) => setMinutes(e.target.value)} />
              </label>
              <label className="field">
                <span>Note</span>
                <input value={note} onChange={(e) => setNote(e.target.value)} />
              </label>
            </div>
            <button className="button small" disabled={form.busy || (!toPage && !minutes && !note)}>
              Log reading
            </button>
          </form>
        )}
        <Field label="Takeaways" optional>
          <textarea rows={3} value={takeaways} onChange={(e) => setTakeaways(e.target.value)} />
        </Field>
        <fieldset className="field">
          <legend>Rating</legend>
          <div className="chip-row" role="radiogroup" aria-label="Rating">
            {[1, 2, 3, 4, 5].map((value) => (
              <button key={value} type="button" role="radio" aria-checked={rating === value} className="chip small" onClick={() => setRating(value)}>
                {value}
              </button>
            ))}
          </div>
        </fieldset>
        {form.error && <p className="form-error" role="alert">{form.error}</p>}
        <div className="action-strip">
          {current.status !== "finished" && (
            <button type="button" className="button small" onClick={() => status("finished")}>
              <Icon name="check" size={18} /> Finished
            </button>
          )}
          {current.status === "want" && (
            <button type="button" className="button small secondary" onClick={() => status("reading")}>
              Start reading
            </button>
          )}
          {["want", "reading"].includes(current.status) && (
            <button type="button" className="button small secondary" onClick={() => status("abandoned")}>
              Stop
            </button>
          )}
          {["finished", "abandoned"].includes(current.status) && (
            <button type="button" className="button small secondary" onClick={() => status("reading")}>
              Read again
            </button>
          )}
        </div>
        {logs.data && logs.data.logs.length > 0 && (
          <ol className="history-list compact">
            {logs.data.logs.map((row) => (
              <li key={row.id}>
                <b>{formatDate(row.local_date)}</b>
                <span>
                  {row.pages ? `${row.pages} pages` : ""}
                  {row.pages && row.minutes ? " · " : ""}
                  {row.minutes ? `${row.minutes} min` : ""}
                </span>
                {row.note && <p>{row.note}</p>}
              </li>
            ))}
          </ol>
        )}
      </div>
    </Sheet>
  );
}
