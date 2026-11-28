import { FormEvent, useState } from "react";

import { useApp } from "../../app/context";
import { ConfirmSheet, Field, FormActions } from "../../components/forms";
import { useSubmit } from "../../lib/forms";
import { EmptyState, ErrorState, Icon, Loading, Meter, ScreenHead, Sheet } from "../../components/ui";
import { patch, post } from "../../lib/api";
import { addDays } from "../../lib/time";
import { formatDate } from "../../lib/when";
import { useResource } from "../../lib/useResource";
import type { Route } from "../../app/router";
import type { ActivityEvent, Challenge, Milestone } from "../../lib/types";
import { HistoryPanel, MilestonesPanel } from "../goals/GoalsScreen";
import { ReviewSheet } from "../../components/review";
import { ShareSheet } from "../community/SocialScreens";

const PRESETS = [
  { days: 30, label: "30 days" },
  { days: 90, label: "90 days" },
  { days: 96, label: "96 days" },
  { days: 365, label: "A year" },
  { days: 0, label: "Custom" },
];

const STATUS_LABEL: Record<string, string> = {
  draft: "Not started",
  active: "Active",
  paused: "Paused",
  completed: "Completed",
  cancelled: "Stopped",
};

export function ChallengesScreen({ route }: { route: Route }) {
  if (route.path[1]) return <ChallengeDetail id={route.path[1]} />;
  return <ChallengeList />;
}

function ChallengeList() {
  const app = useApp();
  const current = useResource<(Challenge & { description: string })[]>("/challenges");
  const archived = useResource<(Challenge & { description: string })[]>("/challenges?archived=only");
  const [editing, setEditing] = useState<Challenge | "new" | null>(null);
  const [confirm, setConfirm] = useState<{ challenge: Challenge; action: "completed" | "cancelled" | "archive" } | null>(null);
  const [pausing, setPausing] = useState<Challenge | null>(null);

  async function update(challenge: Challenge, body: Record<string, unknown>, message: string) {
    try {
      await patch(`/challenges/${challenge.id}`, body);
      if (body.status === "completed") app.celebrate(challenge.name, "Challenge completed");
      else app.toast(message, "success");
      app.refresh();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not update", "error");
    }
  }
  async function act(challenge: Challenge, path: string, message: string) {
    try {
      await post(`/challenges/${challenge.id}/${path}`);
      app.toast(message, "success");
      app.refresh();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not update", "error");
    }
  }

  const list = current.data ?? [];
  const groups = [
    { title: "Now", items: list.filter((c) => ["active", "paused"].includes(c.status) && c.phase !== "upcoming") },
    { title: "Upcoming", items: list.filter((c) => c.status === "draft" || (c.phase === "upcoming" && !["completed", "cancelled"].includes(c.status))) },
    { title: "Finished", items: list.filter((c) => ["completed", "cancelled"].includes(c.status) || (c.phase === "completed" && c.status === "active")) },
  ];

  return (
    <section className="screen" aria-labelledby="challenges-title">
      <ScreenHead
        eyebrow="Plan · Challenges"
        title="Challenges"
        lead="Time-boxed pushes: 30, 90 or 96 days, a year, or your own length. Your history continues across all of them."
        back={{ href: "#/plan", label: "Plan" }}
        action={
          <button type="button" className="button small" onClick={() => setEditing("new")}>
            <Icon name="plus" size={18} /> New
          </button>
        }
      />
      {current.error ? (
        <ErrorState message={current.error} onRetry={current.reload} />
      ) : !current.data ? (
        <Loading label="Loading challenges" />
      ) : list.length === 0 ? (
        <EmptyState icon="challenge" title="No challenges yet" body="Start a 96-day challenge, an annual plan for next year, or any length you choose." action={<button type="button" className="button" onClick={() => setEditing("new")}>Start a challenge</button>} />
      ) : (
        groups
          .filter((group) => group.items.length)
          .map((group) => (
            <section key={group.title} aria-label={group.title}>
              <h2 className="section-title">{group.title}</h2>
              <ul className="card-list">
                {group.items.map((challenge) => (
                  <li key={challenge.id} className="entity-card static">
                    <div className="entity-card-top">
                      <span className="eyebrow">
                        {STATUS_LABEL[challenge.status] ?? challenge.status}
                        {challenge.is_primary && " · Primary"}
                      </span>
                      <span className="tag">{challenge.total_days} days</span>
                    </div>
                    <h2>
                      <a href={`#/challenges/${challenge.id}`}>{challenge.name}</a>
                    </h2>
                    <p className="muted small">
                      {formatDate(challenge.start_date)} – {formatDate(challenge.end_date)}
                      {challenge.phase === "active" && ` · day ${challenge.current_day} of ${challenge.total_days}, ${challenge.days_remaining} left`}
                    </p>
                    {challenge.phase === "active" && <Meter value={challenge.current_day} max={challenge.total_days} label={`${challenge.name}: day ${challenge.current_day} of ${challenge.total_days}`} />}
                    <div className="action-strip">
                      {challenge.status === "draft" && <button type="button" className="button small" onClick={() => update(challenge, { status: "active" }, "Challenge started")}>Start</button>}
                      <a className="button small" href={`#/challenges/${challenge.id}`}>Open</a>
                      {challenge.status === "active" && <button type="button" className="button small secondary" onClick={() => setPausing(challenge)}>Pause</button>}
                      {challenge.status === "paused" && <button type="button" className="button small" onClick={() => setPausing(challenge)}>Resume</button>}
                      {["active", "paused"].includes(challenge.status) && <button type="button" className="button small secondary" onClick={() => setConfirm({ challenge, action: "completed" })}>Complete</button>}
                      {!challenge.is_primary && !["completed", "cancelled"].includes(challenge.status) && <button type="button" className="button small secondary" onClick={() => act(challenge, "set-primary", "Now your primary challenge")}>Make primary</button>}
                      <button type="button" className="button small secondary" onClick={() => setEditing(challenge)}>Edit</button>
                      <button type="button" className="button small secondary" onClick={() => setConfirm({ challenge, action: "archive" })}>Archive</button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ))
      )}
      {archived.data && archived.data.length > 0 && (
        <details className="collapsible">
          <summary>Archived ({archived.data.length})</summary>
          <ul className="link-list">
            {archived.data.map((challenge) => (
              <li key={challenge.id} className="link-row">
                <span>{challenge.name}</span>
                <button type="button" className="text-button" onClick={() => act(challenge, "restore", "Restored")}>Restore</button>
              </li>
            ))}
          </ul>
        </details>
      )}
      <a className="chain-card" href="#/community/groups">
        <span className="chain-step">
          <Icon name="people" /> Group challenges
        </span>
        <b>Take on a challenge together</b>
        <small>Optional. Invite friends, check in daily, cheer each other on. Only what you post is shared.</small>
      </a>
      {editing && <ChallengeSheet challenge={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {pausing && <PauseSheet challenge={pausing} onClose={() => setPausing(null)} />}
      {confirm && (
        <ConfirmSheet
          title={confirm.action === "archive" ? "Archive this challenge?" : "Complete this challenge?"}
          body={
            <p>
              {confirm.action === "archive"
                ? "It leaves your list. Its dates, daily plans and everything done during it stay in your history."
                : "It is recorded in My Journey as a finished chapter."}
            </p>
          }
          confirmLabel={confirm.action === "archive" ? "Archive" : "Complete"}
          onConfirm={() => (confirm.action === "archive" ? act(confirm.challenge, "archive", "Archived") : update(confirm.challenge, { status: confirm.action }, "Completed"))}
          onClose={() => setConfirm(null)}
        />
      )}
    </section>
  );
}

function ChallengeSheet({ challenge, onClose }: { challenge: Challenge | null; onClose: () => void }) {
  const app = useApp();
  const [preset, setPreset] = useState(challenge ? 0 : 96);
  const [draft, setDraft] = useState({
    name: challenge?.name ?? "",
    description: (challenge as Challenge & { description?: string })?.description ?? "",
    start_date: challenge?.start_date ?? app.today,
    end_date: challenge?.end_date ?? addDays(app.today, 95),
  });
  const form = useSubmit();
  function choose(days: number) {
    setPreset(days);
    if (days) setDraft((current) => ({ ...current, end_date: addDays(current.start_date, days - 1) }));
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft.name.trim()) {
      form.setFields({ name: "Name the challenge." });
      return;
    }
    if (draft.end_date < draft.start_date) {
      form.setFields({ end_date: "The end date cannot be before the start." });
      return;
    }
    const body = { ...draft, name: draft.name.trim(), ...(challenge ? {} : { status: draft.start_date <= app.today ? "active" : "draft" }) };
    const saved = await form.run((key) => (challenge ? patch(`/challenges/${challenge.id}`, body) : post("/challenges", body, { idempotencyKey: key })), challenge ? "Saved" : "Challenge created");
    if (saved) onClose();
  }
  return (
    <Sheet title={challenge ? "Edit challenge" : "New challenge"} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <Field label="Name" error={form.fields.name}>
          <input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} maxLength={120} placeholder="e.g. Road to 2027" />
        </Field>
        <fieldset className="field">
          <legend>Length</legend>
          <div className="chip-row" role="radiogroup" aria-label="Length">
            {PRESETS.map((option) => (
              <button key={option.label} type="button" role="radio" aria-checked={preset === option.days} className="chip small" onClick={() => choose(option.days)}>
                {option.label}
              </button>
            ))}
          </div>
        </fieldset>
        <div className="field-row">
          <Field label="Starts">
            <input
              type="date"
              value={draft.start_date}
              onChange={(e) => setDraft((current) => ({ ...current, start_date: e.target.value, end_date: preset ? addDays(e.target.value, preset - 1) : current.end_date }))}
            />
          </Field>
          <Field label="Ends" error={form.fields.end_date}>
            <input type="date" value={draft.end_date} onChange={(e) => (setPreset(0), setDraft({ ...draft, end_date: e.target.value }))} />
          </Field>
        </div>
        <Field label="Intention" optional>
          <textarea rows={3} value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
        </Field>
        <FormActions busy={form.busy} error={form.error} submitLabel={challenge ? "Save" : "Create"} onCancel={onClose} />
      </form>
    </Sheet>
  );
}

function PauseSheet({ challenge, onClose }: { challenge: Challenge; onClose: () => void }) {
  const app = useApp();
  const [reason, setReason] = useState("");
  const [extend, setExtend] = useState(true);
  const form = useSubmit();
  const resuming = challenge.status === "paused";
  async function submit(event: FormEvent) {
    event.preventDefault();
    const done = await form.run(
      () => post(`/challenges/${challenge.id}/${resuming ? "resume" : "pause"}`, resuming ? { extend } : { reason }),
      resuming ? "Resumed" : "Paused. Paused days are never counted as missed.",
    );
    if (done) {
      app.refresh();
      onClose();
    }
  }
  return (
    <Sheet title={resuming ? "Resume challenge" : "Pause challenge"} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        {resuming ? (
          <label className="check-field">
            <input type="checkbox" checked={extend} onChange={(e) => setExtend(e.target.checked)} />
            <span>Add the paused days to the end date, so the challenge still asks for {challenge.total_days} days of effort.</span>
          </label>
        ) : (
          <Field label="Why are you pausing?" optional hint="Kept with the challenge's history.">
            <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
          </Field>
        )}
        <FormActions busy={form.busy} error={form.error} submitLabel={resuming ? "Resume" : "Pause"} onCancel={onClose} />
      </form>
    </Sheet>
  );
}

type ChallengeOverview = {
  challenge: Challenge & { description: string };
  facts: { days_elapsed: number; days_paused: number; checked_in: number; missed: number; milestones_done: number; milestones_total: number };
  checkins: { id: string; local_date: string; done: boolean; note: string }[];
  pauses: { id: string; paused_on: string; resumed_on: string | null; reason: string; extended_days: number }[];
  milestones: Milestone[];
  reviews: { id: string; rating: number | null; decision: string; answers: Record<string, string>; created_at: string }[];
  history: ActivityEvent[];
};

function ChallengeDetail({ id }: { id: string }) {
  const app = useApp();
  const { data, error, reload } = useResource<ChallengeOverview>(`/challenges/${id}/overview`);
  const [note, setNote] = useState("");
  const [sheet, setSheet] = useState<null | "pause" | "review" | "share">(null);
  const form = useSubmit();
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading challenge" />;
  const { challenge, facts } = data;
  const byDate = new Map(data.checkins.map((row) => [row.local_date, row]));
  const paused = (day: string) => data.pauses.some((p) => p.paused_on <= day && (!p.resumed_on || day < p.resumed_on));
  const days: string[] = [];
  for (let day = challenge.start_date; day <= challenge.end_date && days.length < 400; day = addDays(day, 1)) days.push(day);
  const today = byDate.get(app.today);
  const canCheckIn = ["active"].includes(challenge.status) && challenge.start_date <= app.today && app.today <= challenge.end_date;

  async function checkIn(done: boolean, date = app.today) {
    const saved = await form.run(() => post(`/challenges/${id}/checkins`, { local_date: date, done, note }), done ? "Checked in" : "Recorded honestly. Tomorrow is a new day.");
    if (saved) {
      setNote("");
      reload();
    }
  }

  return (
    <section className="screen" aria-labelledby="challenge-title">
      <ScreenHead
        eyebrow={`Challenge · ${STATUS_LABEL[challenge.status] ?? challenge.status}${challenge.is_primary ? " · Primary" : ""}`}
        title={challenge.name}
        lead={challenge.description || undefined}
        back={{ href: "#/challenges", label: "Challenges" }}
      />
      <section className="panel">
        <p className="muted">
          {formatDate(challenge.start_date)} – {formatDate(challenge.end_date)}
          {challenge.phase === "active" && ` · day ${challenge.current_day} of ${challenge.total_days}`}
        </p>
        <Meter value={challenge.current_day} max={challenge.total_days} label={`Day ${challenge.current_day} of ${challenge.total_days}`} />
        <dl className="facts">
          <div><dt>Checked in</dt><dd>{facts.checked_in}</dd></div>
          <div><dt>Missed</dt><dd>{facts.missed}</dd></div>
          <div><dt>Paused days</dt><dd>{facts.days_paused}</dd></div>
          <div><dt>Milestones</dt><dd>{facts.milestones_done} of {facts.milestones_total}</dd></div>
        </dl>
        {canCheckIn && (
          <div className="checkin-form">
            {today ? (
              <p className="notice success-notice">{today.done ? "You checked in today." : "Today is recorded as missed."} {today.note}</p>
            ) : (
              <>
                <label className="field">
                  <span>Today's note <small className="optional">optional</small></span>
                  <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="What did you do for this challenge today?" />
                </label>
                <div className="button-row">
                  <button type="button" className="button" disabled={form.busy || !app.online} onClick={() => checkIn(true)}>
                    <Icon name="check" size={18} /> I showed up today
                  </button>
                  <button type="button" className="button secondary" disabled={form.busy || !app.online} onClick={() => checkIn(false)}>
                    Not today
                  </button>
                </div>
              </>
            )}
            {form.error && <p className="form-error" role="alert">{form.error}</p>}
          </div>
        )}
        {challenge.status === "paused" && <p className="notice">Paused. Paused days are never counted as missed.</p>}
        <div className="action-strip">
          {["active", "paused"].includes(challenge.status) && (
            <button type="button" className="button small secondary" onClick={() => setSheet("pause")}>
              {challenge.status === "paused" ? "Resume" : "Pause"}
            </button>
          )}
          <button type="button" className="button small secondary" onClick={() => setSheet("review")}>
            <Icon name="review" size={18} /> Reflect on it
          </button>
          <button type="button" className="button small secondary" onClick={() => setSheet("share")}>
            <Icon name="people" size={18} /> Share
          </button>
        </div>
      </section>

      <section className="panel" aria-labelledby="days-title">
        <h2 id="days-title">Every day</h2>
        <ol className="day-dots" aria-label="Check-ins by day">
          {days.map((day, index) => {
            const row = byDate.get(day);
            const state = row ? (row.done ? "done" : "missed") : paused(day) ? "paused" : day > app.today ? "future" : "empty";
            const label = `Day ${index + 1}, ${formatDate(day)}: ${state === "empty" ? "no check-in" : state}`;
            return (
              <li key={day} className={`day-dot ${state}`} title={label}>
                <span className="sr-only">{label}</span>
              </li>
            );
          })}
        </ol>
        <p className="legend">
          <span><i className="day-dot done" /> showed up</span>
          <span><i className="day-dot missed" /> missed</span>
          <span><i className="day-dot paused" /> paused</span>
          <span><i className="day-dot empty" /> not recorded</span>
        </p>
      </section>

      <MilestonesPanel parent={{ challenge: id }} milestones={data.milestones} />

      {data.pauses.length > 0 && (
        <section className="panel">
          <h2>Pauses</h2>
          <ol className="history-list">
            {data.pauses.map((pause) => (
              <li key={pause.id}>
                <b>
                  {formatDate(pause.paused_on)} – {pause.resumed_on ? formatDate(pause.resumed_on) : "now"}
                </b>
                {pause.extended_days > 0 && <span>End date moved {pause.extended_days} days</span>}
                {pause.reason && <p>{pause.reason}</p>}
              </li>
            ))}
          </ol>
        </section>
      )}

      {data.reviews.length > 0 && (
        <section className="panel">
          <h2>Reflections</h2>
          <ol className="history-list">
            {data.reviews.map((review) => (
              <li key={review.id}>
                <a href={`#/reviews/${review.id}`}>
                  <b>{formatDate(review.created_at.slice(0, 10))}</b>
                </a>
                {review.answers.learned && <p>Learnt: {review.answers.learned}</p>}
              </li>
            ))}
          </ol>
        </section>
      )}

      <HistoryPanel events={data.history} />
      {sheet === "pause" && <PauseSheet challenge={challenge} onClose={() => (setSheet(null), reload())} />}
      {sheet === "review" && <ReviewSheet kind="challenge" subject={{ challenge: id }} onClose={() => setSheet(null)} onSaved={() => reload()} />}
      {sheet === "share" && <ShareSheet subject={{ type: "challenge", id, label: challenge.name }} onClose={() => setSheet(null)} />}
    </section>
  );
}
