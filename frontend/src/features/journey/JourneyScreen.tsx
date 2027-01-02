import { FormEvent, useState } from "react";

import { useApp } from "../../app/context";
import { Field, FormActions } from "../../components/forms";
import { UploadButton } from "../../components/media";
import { useSubmit } from "../../lib/forms";
import { EmptyState, ErrorState, Icon, Loading, ScreenHead, Sheet } from "../../components/ui";
import { api, patch, post } from "../../lib/api";
import { formatMinutes } from "../../lib/format";
import { formatDate, monthLabel } from "../../lib/when";
import { useResource } from "../../lib/useResource";
import type { Goal, JournalEntry, JournalKind, Journey, JourneyEntry, Project, Task } from "../../lib/types";

const ENTRY_META: Record<string, { label: string; icon: string; tone: string }> = {
  goal_completed: { label: "Goal completed", icon: "goal", tone: "gold" },
  milestone_completed: { label: "Milestone reached", icon: "flag", tone: "green" },
  project_completed: { label: "Project completed", icon: "project", tone: "gold" },
  vision_realised: { label: "Vision realised", icon: "vision", tone: "gold" },
  learning_completed: { label: "Learning completed", icon: "roadmaps", tone: "blue" },
  roadmap_completed: { label: "Roadmap completed", icon: "roadmaps", tone: "gold" },
  challenge_completed: { label: "Challenge completed", icon: "challenge", tone: "gold" },
  goal_carried_forward: { label: "Carried forward", icon: "chevronRight", tone: "muted" },
  achievement: { label: "Achievement", icon: "sparkle", tone: "green" },
  evidence: { label: "Evidence", icon: "link", tone: "muted" },
  weekly_review: { label: "Weekly review", icon: "insights", tone: "muted" },
  journal_reflection: { label: "Reflection", icon: "me", tone: "muted" },
  journal_decision: { label: "Decision", icon: "flag", tone: "blue" },
  journal_challenge: { label: "Challenge overcome", icon: "challenge", tone: "green" },
  journal_lesson: { label: "Lesson", icon: "sparkle", tone: "blue" },
  journal_moment: { label: "Moment", icon: "sparkle", tone: "muted" },
  journal_review: { label: "Review", icon: "insights", tone: "blue" },
  journal_intention: { label: "Intention", icon: "vision", tone: "blue" },
  journal_gratitude: { label: "Gratitude", icon: "heart", tone: "green" },
};

const JOURNAL_KINDS: [JournalKind, string][] = [
  ["reflection", "Reflection"],
  ["decision", "Important decision"],
  ["challenge", "Challenge overcome"],
  ["lesson", "Lesson learned"],
  ["moment", "Moment worth keeping"],
  ["review", "Monthly or annual review"],
  ["intention", "Intention or manifestation"],
  ["gratitude", "Gratitude"],
];

type Filter = "all" | "milestones" | "learning" | "journal" | "evidence";
const FILTER_TYPES: Record<Exclude<Filter, "all">, (type: string) => boolean> = {
  milestones: (type) => ["goal_completed", "milestone_completed", "project_completed", "vision_realised", "challenge_completed", "roadmap_completed", "achievement"].includes(type),
  learning: (type) => ["learning_completed", "roadmap_completed"].includes(type),
  journal: (type) => type.startsWith("journal_") || type === "weekly_review",
  evidence: (type) => type === "evidence",
};

export function JourneyScreen() {
  const app = useApp();
  const [year, setYear] = useState(() => Number(app.today.slice(0, 4)));
  const [filter, setFilter] = useState<Filter>("all");
  const [writing, setWriting] = useState(false);
  const [editing, setEditing] = useState<JournalEntry | null>(null);
  const [achieving, setAchieving] = useState(false);
  const [yearEnd, setYearEnd] = useState(false);
  const { data, error, reload } = useResource<Journey>(`/journey?year=${year}`);
  const thisYear = Number(app.today.slice(0, 4));
  const isDecember = app.today.slice(5, 7) === "12";

  return (
    <section className="screen journey" aria-labelledby="journey-title">
      <ScreenHead
        eyebrow="Me · My Journey"
        title="Your record of growth"
        lead="Everything you finish, learn and decide, kept year after year. Challenges come and go; this history does not reset."
        action={
          <span className="button-row">
            <button type="button" className="button small secondary" onClick={() => setAchieving(true)}>
              <Icon name="sparkle" size={18} /> Achievement
            </button>
            <button type="button" className="button small" onClick={() => setWriting(true)}>
              <Icon name="plus" size={18} /> Write
            </button>
          </span>
        }
      />
      {data && (
        <div className="chip-scroll" role="tablist" aria-label="Year">
          {data.years.map((value) => (
            <button key={value} type="button" role="tab" aria-selected={year === value} className="chip small" onClick={() => setYear(value)}>
              {value === thisYear ? `${value} · this year` : value}
            </button>
          ))}
        </div>
      )}
      {error ? (
        <ErrorState message={error} onRetry={reload} />
      ) : !data ? (
        <Loading label="Loading your journey" />
      ) : (
        <>
          <section className="journey-summary" aria-label={`${year} in numbers`}>
            <Stat value={data.summary.goals_completed} label="goals completed" />
            <Stat value={data.summary.milestones_completed} label="milestones" />
            <Stat value={data.summary.learning_completed} label="learning items" />
            <Stat value={data.summary.projects_completed} label="projects finished" />
            <Stat value={data.summary.tasks_completed} label="tasks done" />
            <Stat value={formatMinutes(data.summary.focus_minutes)} label="focused" />
          </section>

          {(year < thisYear || (year === thisYear && isDecember)) && (
            <button type="button" className="notice-panel year-end" onClick={() => setYearEnd(true)}>
              <Icon name="flag" />
              <span>
                <b>Close {year} deliberately</b>
                <small>Choose which unfinished goals continue. Nothing is copied forward automatically.</small>
              </span>
              <Icon name="chevronRight" />
            </button>
          )}

          {data.chapters.length > 0 && (
            <section aria-labelledby="chapters-title">
              <h2 id="chapters-title" className="section-title">
                Chapters
              </h2>
              <ul className="chapter-list">
                {data.chapters.map((chapter) => (
                  <li key={chapter.id} className={`chapter status-${chapter.status}`}>
                    <b>{chapter.name}</b>
                    <small>
                      {formatDate(chapter.start_date)} – {formatDate(chapter.end_date)} · {chapter.total_days} days · {chapter.status}
                    </small>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <div className="chip-scroll" role="tablist" aria-label="Show">
            {(
              [
                ["all", "Everything"],
                ["milestones", "Achievements"],
                ["learning", "Learning"],
                ["journal", "Reflections"],
                ["evidence", "Evidence"],
              ] as [Filter, string][]
            ).map(([value, label]) => (
              <button key={value} type="button" role="tab" aria-selected={filter === value} className="chip small" onClick={() => setFilter(value)}>
                {label}
              </button>
            ))}
          </div>

          <Timeline
            entries={data.entries.filter((entry) => filter === "all" || FILTER_TYPES[filter](entry.type))}
            months={data.months}
            onEditJournal={async (id) => {
              const entry = await api<JournalEntry>(`/journal/${id}`);
              setEditing(entry);
            }}
          />
          {data.truncated && <p className="muted small">Showing the most recent 400 entries for {year}.</p>}
        </>
      )}
      {achieving && <AchievementSheet onClose={() => (setAchieving(false), reload())} />}
      {writing && <JournalSheet onClose={() => (setWriting(false), reload())} />}
      {editing && <JournalSheet entry={editing} onClose={() => (setEditing(null), reload())} />}
      {yearEnd && <YearEndSheet year={year} onClose={() => setYearEnd(false)} />}
    </section>
  );
}

function Stat({ value, label }: { value: number | string; label: string }) {
  return (
    <div className="stat">
      <b>{value}</b>
      <span>{label}</span>
    </div>
  );
}

function Timeline({
  entries,
  months,
  onEditJournal,
}: {
  entries: JourneyEntry[];
  months: Journey["months"];
  onEditJournal: (id: string) => void;
}) {
  if (!entries.length && !months.length)
    return (
      <EmptyState
        icon="journey"
        title="Your journey starts with the first thing you finish"
        body="Complete a milestone, finish a learning item, record an achievement or write down a decision. It will appear here, dated and kept."
      />
    );
  const byMonth = new Map<string, JourneyEntry[]>();
  for (const entry of entries) {
    const key = entry.date.slice(0, 7);
    byMonth.set(key, [...(byMonth.get(key) ?? []), entry]);
  }
  const keys = Array.from(new Set([...byMonth.keys(), ...months.map((m) => m.month)])).sort().reverse();
  return (
    <div className="journey-timeline">
      {keys.map((key) => {
        const month = months.find((m) => m.month === key);
        const items = byMonth.get(key) ?? [];
        return (
          <section key={key} aria-label={monthLabel(key)}>
            <header className="month-head">
              <h3>{monthLabel(key)}</h3>
              {month && (
                <small>
                  {month.tasks_completed} {month.tasks_completed === 1 ? "task" : "tasks"} done · {formatMinutes(month.focus_minutes)} focused
                  {month.top_areas.length > 0 && ` · mostly ${month.top_areas.map(([name]) => name).join(", ")}`}
                </small>
              )}
            </header>
            <ol className="timeline-entries">
              {items.map((entry) => {
                const meta = ENTRY_META[entry.type] ?? { label: entry.type, icon: "sparkle", tone: "muted" };
                const note = (entry.detail.note || entry.detail.body || entry.detail.description || entry.detail.wins) as string | undefined;
                const url = entry.detail.url || entry.detail.evidence_url;
                return (
                  <li key={entry.id} className={`timeline-entry tone-${meta.tone}`}>
                    <span className="timeline-icon" aria-hidden="true">
                      <Icon name={meta.icon} size={16} />
                    </span>
                    <div>
                      <small className="eyebrow">
                        {meta.label} · {formatDate(entry.date)}
                      </small>
                      <b>{entry.title}</b>
                      {typeof entry.detail.roadmap === "string" && <small className="muted">{entry.detail.roadmap}</small>}
                      {typeof entry.detail.goal === "string" && <small className="muted">Goal: {entry.detail.goal}</small>}
                      {typeof entry.detail.project === "string" && <small className="muted">Project: {entry.detail.project}</small>}
                      {typeof entry.detail.task === "string" && <small className="muted">Task: {entry.detail.task}</small>}
                      {typeof entry.detail.vision === "string" && <small className="muted">Vision: {entry.detail.vision}</small>}
                      {note && <p className="clamp-3">{String(note)}</p>}
                      {entry.subject_type === "journal" && entry.subject_id && (
                        <button type="button" className="text-button small" onClick={() => onEditJournal(entry.subject_id!)}>
                          Edit entry
                        </button>
                      )}
                      {typeof url === "string" && url && (
                        <a href={url} target="_blank" rel="noreferrer noopener" className="small">
                          Open evidence
                        </a>
                      )}
                      {entry.detail.edited === true && <small className="muted">Edited · earlier wording kept</small>}
                    </div>
                  </li>
                );
              })}
            </ol>
          </section>
        );
      })}
    </div>
  );
}

function JournalSheet({ entry, onClose }: { entry?: JournalEntry; onClose: () => void }) {
  const app = useApp();
  const goals = useResource<Goal[]>("/goals");
  const projects = useResource<Project[]>("/projects");
  const tasks = useResource<Task[]>("/tasks");
  const [draft, setDraft] = useState({
    kind: (entry?.kind ?? "reflection") as JournalKind,
    title: entry?.title ?? "",
    body: entry?.body ?? "",
    local_date: entry?.local_date ?? app.today,
    goal: entry?.goal ?? "",
    project: entry?.project ?? "",
    task: entry?.task ?? "",
  });
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft.title.trim()) {
      form.setFields({ title: "Give it a title." });
      return;
    }
    const body = {
      kind: draft.kind,
      title: draft.title.trim(),
      body: draft.body,
      local_date: draft.local_date,
      goal: draft.goal || null,
      project: draft.project || null,
      task: draft.task || null,
    };
    const saved = await form.run(
      (key) => (entry ? patch(`/journal/${entry.id}`, body) : post("/journal", body, { idempotencyKey: key })),
      entry ? "Journal entry updated" : "Added to My Journey",
    );
    if (saved) onClose();
  }
  async function archive() {
    if (!entry) return;
    const saved = await form.run(() => post(`/journal/${entry.id}/archive`), "Journal entry archived");
    if (saved) onClose();
  }
  return (
    <Sheet title={entry ? "Edit journal entry" : "Write in My Journey"} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <Field label="Kind">
          <select value={draft.kind} onChange={(e) => setDraft({ ...draft, kind: e.target.value as JournalKind })}>
            {JOURNAL_KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Title" error={form.fields.title}>
          <input value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} maxLength={180} />
        </Field>
        <Field label="In your words" optional>
          <textarea rows={6} value={draft.body} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />
        </Field>
        <Field label="Date" error={form.fields.local_date}>
          <input type="date" value={draft.local_date} onChange={(e) => setDraft({ ...draft, local_date: e.target.value })} />
        </Field>
        <Field label="Related goal" optional>
          <select value={draft.goal} onChange={(e) => setDraft({ ...draft, goal: e.target.value })}>
            <option value="">None</option>
            {(goals.data ?? []).map((goal) => (
              <option key={goal.id} value={goal.id}>{goal.title}</option>
            ))}
          </select>
        </Field>
        <Field label="Related project" optional>
          <select value={draft.project} onChange={(e) => setDraft({ ...draft, project: e.target.value })}>
            <option value="">None</option>
            {(projects.data ?? []).map((project) => (
              <option key={project.id} value={project.id}>{project.name}</option>
            ))}
          </select>
        </Field>
        <Field label="Related task" optional>
          <select value={draft.task} onChange={(e) => setDraft({ ...draft, task: e.target.value })}>
            <option value="">None</option>
            {(tasks.data ?? []).map((task) => (
              <option key={task.id} value={task.id}>{task.title}</option>
            ))}
          </select>
        </Field>
        {entry && entry.revisions.length > 0 && (
          <p className="hint">Earlier wording is kept. {entry.revisions.length} previous version{entry.revisions.length === 1 ? "" : "s"}.</p>
        )}
        <FormActions busy={form.busy} error={form.error} submitLabel="Save" onCancel={onClose} />
        {entry && (
          <button type="button" className="button secondary" disabled={form.busy || !app.online} onClick={archive}>
            Archive entry
          </button>
        )}
      </form>
    </Sheet>
  );
}

function YearEndSheet({ year, onClose }: { year: number; onClose: () => void }) {
  const app = useApp();
  const { data, error } = useResource<{ year: number; goals: Goal[] }>(`/journey/year-end?year=${year}`);
  const [chosen, setChosen] = useState<Record<string, string>>({});
  const form = useSubmit();
  const nextDefault = `${year + 1}-12-31`;

  async function submit(event: FormEvent) {
    event.preventDefault();
    const entries = Object.entries(chosen);
    if (!entries.length) {
      form.setError("Choose at least one goal to continue, or close this.");
      return;
    }
    const done = await form.run(async () => {
      for (const [id, date] of entries) await post(`/goals/${id}/carry-forward`, { target_date: date, note: `Continued from ${year}` });
      return true;
    }, `${entries.length} goal${entries.length === 1 ? "" : "s"} continue into ${year + 1}`);
    if (done) onClose();
  }

  return (
    <Sheet title={`Close ${year}`} onClose={onClose}>
      {error ? (
        <ErrorState message={error} />
      ) : !data ? (
        <Loading />
      ) : data.goals.length === 0 ? (
        <p className="inline-empty">No unfinished goals are due by the end of {year}.</p>
      ) : (
        <form className="form" onSubmit={submit}>
          <p className="muted">Tick the goals that should continue and give each a new target date. Unticked goals stay as they are, in {year}'s chapter.</p>
          <ul className="year-end-list">
            {data.goals.map((goal) => (
              <li key={goal.id}>
                <label className="check-field">
                  <input
                    type="checkbox"
                    checked={goal.id in chosen}
                    onChange={(e) =>
                      setChosen((current) => {
                        const next = { ...current };
                        if (e.target.checked) next[goal.id] = nextDefault;
                        else delete next[goal.id];
                        return next;
                      })
                    }
                  />
                  <span>
                    <b>{goal.title}</b>
                    <small>{goal.target_date ? `Was due ${formatDate(goal.target_date)}` : "No target date"}</small>
                  </span>
                </label>
                {goal.id in chosen && (
                  <input type="date" aria-label={`New target date for ${goal.title}`} min={app.today} value={chosen[goal.id]} onChange={(e) => setChosen({ ...chosen, [goal.id]: e.target.value })} />
                )}
              </li>
            ))}
          </ul>
          <FormActions busy={form.busy} error={form.error} submitLabel="Continue selected goals" onCancel={onClose} />
        </form>
      )}
    </Sheet>
  );
}

/** Record an achievement worth remembering, with optional evidence. */
function AchievementSheet({ onClose }: { onClose: () => void }) {
  const app = useApp();
  const [draft, setDraft] = useState({ title: "", description: "", local_date: app.today, area: "" });
  const [link, setLink] = useState("");
  const [photo, setPhoto] = useState<{ id: string; name: string } | null>(null);
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft.title.trim()) return form.setFields({ title: "What did you achieve?" });
    if (link && !link.startsWith("https://")) return form.setFields({ url: "Use an https:// link." });
    const saved = await form.run(async (key) => {
      const created = await post<{ id: string }>(
        "/accomplishments",
        { ...draft, title: draft.title.trim(), area: draft.area || null, timezone_name: app.user.timezone },
        { idempotencyKey: key },
      );
      if (link) await post("/evidence", { kind: /^https:\/\/(www\.)?github\.com\//.test(link) ? "github" : "url", url: link, accomplishment: created.id });
      if (photo) await post("/evidence", { kind: "image", attachment: photo.id, accomplishment: created.id });
      return created;
    }, "Achievement recorded in My Journey");
    if (saved) {
      app.celebrate(draft.title.trim(), "Achievement recorded");
      onClose();
    }
  }
  return (
    <Sheet title="Record an achievement" onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <Field label="Achievement" error={form.fields.title}>
          <input value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} maxLength={200} placeholder="e.g. Gave my first conference talk" />
        </Field>
        <div className="field-row">
          <Field label="Date">
            <input type="date" max={app.today} value={draft.local_date} onChange={(e) => setDraft({ ...draft, local_date: e.target.value })} />
          </Field>
          <Field label="Workstream" optional>
            <select value={draft.area} onChange={(e) => setDraft({ ...draft, area: e.target.value })}>
              <option value="">None</option>
              {app.areas.map((area) => (
                <option key={area.id} value={area.id}>
                  {area.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <Field label="What happened" optional>
          <textarea rows={3} value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
        </Field>
        <Field label="Evidence link" optional error={form.fields.url}>
          <input type="url" inputMode="url" value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://…" />
        </Field>
        <div className="field">
          {photo ? (
            <p className="hint">
              {photo.name}{" "}
              <button type="button" className="text-button" onClick={() => setPhoto(null)}>
                Remove
              </button>
            </p>
          ) : (
            <UploadButton label="Add a photo" images onUploaded={(file) => setPhoto({ id: file.id, name: file.filename })} />
          )}
        </div>
        <FormActions busy={form.busy} error={form.error} submitLabel="Record" onCancel={onClose} />
      </form>
    </Sheet>
  );
}
