import { PlanningFields } from "./PlanningFields";
import { FormEvent, useMemo, useState } from "react";

import { areaById, defaultsToFocus, useApp } from "../../app/context";
import { CategoryDot, Sheet, Switch } from "../../components/ui";
import { ApiError, newId, post } from "../../lib/api";
import { durationLabel, formatTime, hhmmToMinutes, localRange, minutesToHHMM, zoned } from "../../lib/time";
import type { Entry, QuickAddDefaults } from "../../lib/types";

const DURATIONS = [15, 30, 45, 60, 90, 120];

function nextHalfHour(timeZone: string) {
  const minutes = zoned(Date.now(), timeZone).minutes;
  return minutesToHHMM(Math.min(23 * 60 + 30, Math.ceil((minutes + 1) / 30) * 30));
}

export function QuickAddSheet({ defaults, onClose }: { defaults: QuickAddDefaults; onClose: () => void }) {
  const app = useApp();
  const [id] = useState(newId);
  const initialStart = defaults.start ?? nextHalfHour(app.user.timezone);
  const [title, setTitle] = useState(defaults.title ?? "");
  const [area, setArea] = useState<string | null>(defaults.area ?? null);
  const [date, setDate] = useState(defaults.date ?? app.today);
  const [start, setStart] = useState(initialStart);
  const [end, setEnd] = useState(defaults.end ?? minutesToHHMM(hhmmToMinutes(initialStart) + (defaults.duration ?? 60)));
  const [tracking, setTracking] = useState<"manual" | "focus">(
    defaults.tracking ?? (defaultsToFocus(areaById(app.areas, defaults.area)) ? "focus" : "manual"),
  );
  const [fixed, setFixed] = useState(defaults.fixed ?? false);
  const [priority, setPriority] = useState(defaults.priority ?? 0);
  const [from, setFrom] = useState("06:00");
  const [until, setUntil] = useState("22:00");
  const [proposal, setProposal] = useState<number | null>(null);
  const [notes, setNotes] = useState(defaults.notes ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [overlap, setOverlap] = useState<ApiError | null>(null);

  const range = useMemo(() => localRange(date || app.today, start, end), [date, start, end, app.today]);
  const duration = (hhmmToMinutes(end) - hhmmToMinutes(start) + 1440) % 1440 || 1440;

  function chooseArea(next: string | null) {
    setArea(next);
    if (!defaults.tracking) setTracking(defaultsToFocus(areaById(app.areas, next)) ? "focus" : "manual");
  }

  async function preview() {
    if (!title.trim() || !date || !start || !end || !from || !until || from >= until) {
      setError("Enter a title, date, times and a planning window ending after it starts.");
      return;
    }
    setBusy(true);
    setError("");
    setOverlap(null);
    try {
      const result = await post<{ placed: { start_minute: number }[]; unscheduled: { reason: string }[] }>("/schedule/propose", {
        date, day_start: hhmmToMinutes(from), day_end: hhmmToMinutes(until),
        add: [{ id, title, start_local: range.start_local, duration_minutes: duration, priority, fixed: false }],
      });
      if (result.placed.length) setProposal(result.placed[0].start_minute);
      else setError(result.unscheduled[0]?.reason ?? "Try another time or date.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not check availability.");
    } finally {
      setBusy(false);
    }
  }

  async function save(allowOverlap = false) {
    const slot = proposal === null ? range : localRange(date, minutesToHHMM(proposal), minutesToHHMM(proposal + duration));
    setBusy(true);
    setError("");
    try {
      const entry = await post<Entry>("/schedule-entries", {
        id,
        title,
        area,
        fixed, priority, tracking,
        description: defaults.description ?? "",
        notes,
        task: defaults.task ?? null,
        roadmap_node: defaults.roadmap_node ?? null,
        start_local: slot.start_local,
        end_local: slot.end_local,
        timezone_name: app.user.timezone,
        allow_overlap: allowOverlap,
      });
      app.toast(`Added “${entry.title}” at ${formatTime(entry.start_at, app.user.timezone)}`, "success");
      app.refresh();
      onClose();
    } catch (err) {
      setProposal(null);
      if (err instanceof ApiError && err.code === "schedule_overlap") setOverlap(err);
      else setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) {
      setError("Give the activity a title.");
      return;
    }
    if (!date || !start || !end) {
      setError("Choose a date, start time and end time.");
      return;
    }
    if (!busy && !overlap) save(false);
  }

  if (proposal !== null) return (
    <Sheet title="Review time" onClose={onClose}>
      <div className="form">
        <h3>{title}</h3>
        <p>{date} · {minutesToHHMM(proposal)}–{minutesToHHMM(proposal + duration)}</p>
        <p>{proposal === hhmmToMinutes(start) ? "Your preferred time is free." : `Instead of ${start}, this is the first opening in your planning window.`} Existing commitments stay in place.</p>
        <div className="button-row">
          <button className="button secondary" disabled={busy} onClick={() => setProposal(null)}>Reject</button>
          <button className="button" disabled={busy || !app.online} onClick={() => save()}>{busy ? "Saving…" : "Accept and save"}</button>
        </div>
      </div>
    </Sheet>
  );

  return (
    <Sheet title="Quick add" onClose={onClose}>
      <form className="quick-add" onSubmit={submit} onChange={() => setOverlap(null)} noValidate>
        <fieldset disabled={busy} className="planning-form">
        {defaults.description && <p className="eyebrow">{defaults.description}</p>}
        <label className="field">
          <span>Title</span>
          <input
            autoFocus
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Study session, groceries, gym…"
            maxLength={200}
            required
            enterKeyHint="next"
          />
        </label>

        <fieldset className="field">
          <legend>Category</legend>
          {!app.allAreas.length && <button type="button" className="text-button" disabled={!app.online} onClick={async () => {
            setBusy(true);
            try { await post("/areas/ensure-defaults"); await app.reloadAreas(); }
            catch { setError("Could not load categories. Try again."); }
            finally { setBusy(false); }
          }}>Add default categories</button>}
          <div className="chip-scroll" role="radiogroup" aria-label="Category">
            <button type="button" role="radio" aria-checked={area === null} className="chip" onClick={() => chooseArea(null)}>
              None
            </button>
            {app.areas.map((item) => (
              <button
                key={item.id}
                type="button"
                role="radio"
                aria-checked={area === item.id}
                className="chip"
                onClick={() => chooseArea(item.id)}
              >
                <CategoryDot color={item.color} />
                {item.name}
              </button>
            ))}
          </div>
        </fieldset>

        <div className="field-row three">
          <label className="field">
            <span>Date</span>
            <input type="date" value={date} onChange={(event) => setDate(event.target.value)} required />
          </label>
          <label className="field">
            <span>Start</span>
            <input
              type="time"
              value={start}
              step={300}
              onChange={(event) => {
                const next = event.target.value;
                if (next) setEnd(minutesToHHMM(hhmmToMinutes(next) + (start && end ? duration : 60)));
                setStart(next);
              }}
              required
            />
          </label>
          <label className="field">
            <span>End</span>
            <input type="time" value={end} step={300} onChange={(event) => setEnd(event.target.value)} required />
          </label>
        </div>
        <div className="chip-row" aria-label="Duration">
          {DURATIONS.map((minutes) => (
            <button
              key={minutes}
              type="button"
              disabled={!start}
              className={`chip small ${duration === minutes ? "active" : ""}`}
              aria-pressed={duration === minutes}
              onClick={() => setEnd(minutesToHHMM(hhmmToMinutes(start) + minutes))}
            >
              {durationLabel(minutes)}
            </button>
          ))}
        </div>
        <p className="hint" aria-live="polite">
          {start && end ? durationLabel(duration) : "Choose both times"}
          {start && end && range.crossesMidnight ? " · ends the next day" : ""}
        </p>

        <PlanningFields {...{ fixed, priority, setFixed, setPriority }} />
        {!fixed && <>
          <details className="more">
            <summary>Planning window · {from}–{until}</summary>
            <div className="field-row">
              <label className="field">From<input type="time" value={from} onChange={e => setFrom(e.target.value)} /></label>
              <label className="field">Until<input type="time" value={until} onChange={e => setUntil(e.target.value)} /></label>
            </div>
          </details>
          <button type="button" className="button secondary" disabled={!app.online} onClick={preview}>Find a free time</button>
        </>}
        <Switch checked={tracking === "focus"} onChange={(value) => setTracking(value ? "focus" : "manual")} title="Track with the focus timer" hint={tracking === "focus" ? "Starting it opens a server-timed focus session." : "Record actual time when you finish."} />

        <details className="more">
          <summary>More options</summary>
          <label className="field">
            <span>Notes</span>
            <textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={3} />
          </label>
        </details>

        </fieldset>
        {error && <p className="form-error" role="alert">{error}</p>}
        {overlap && (
          <div className="overlap" role="alert">
            <p>
              <b>This overlaps</b> {overlap.conflicts.map((item) => `${item.title} (${formatTime(item.start_at, app.user.timezone)}–${formatTime(item.end_at, app.user.timezone)})`).join(", ")}.
            </p>
            <div className="button-row">
              <button type="button" className="button secondary" onClick={() => setOverlap(null)}>
                Change time
              </button>
              {!fixed && <button type="button" className="button" disabled={busy} onClick={() => save(true)}>
                Keep both
              </button>}
            </div>
          </div>
        )}
        {!overlap && (
          <button className="button block" disabled={busy || !app.online}>
            {busy ? "Saving…" : app.online ? "Save" : "Offline — connect to save"}
          </button>
        )}
      </form>
    </Sheet>
  );
}
