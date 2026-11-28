import { useState } from "react";

import { useApp } from "../../app/context";
import type { Route } from "../../app/router";
import { Icon, Switch } from "../../components/ui";
import { post } from "../../lib/api";
import { formatTime } from "../../lib/time";
import type { CalendarStatus, Preferences } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { formatDate } from "../../lib/when";
import { api } from "../../lib/api";

const RESULT: Record<string, { tone: string; text: string }> = {
  connected: { tone: "success", text: "Google Calendar is connected. Your planned activities are being added to a calendar called “CharityOS”." },
  declined: { tone: "notice", text: "Google Calendar was not connected: permission was not given. Nothing changed." },
  failed: { tone: "notice", text: "Connecting did not finish. Please try again; nothing was changed." },
  unreachable: { tone: "notice", text: "Google could not be reached. Please try again in a moment." },
};

/**
 * Two-way sync with one dedicated "CharityOS" calendar in Google. Moving or
 * deleting an event there changes the planned block here; tasks, focus time
 * and evidence are never touched by the calendar.
 */
export function GoogleCalendarPanel({ route }: { route: Route }) {
  const app = useApp();
  const status = useResource<CalendarStatus>("/calendar/google?refresh=1");
  const [busy, setBusy] = useState(false);
  const result = RESULT[route.params.get("calendar") ?? ""];
  const data = status.data;

  async function run(action: () => Promise<unknown>, message?: string) {
    setBusy(true);
    try {
      await action();
      if (message) app.toast(message, "success");
      status.reload();
      app.refresh();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Something went wrong", "error");
    } finally {
      setBusy(false);
    }
  }
  async function connect() {
    setBusy(true);
    try {
      const { auth_url } = await post<{ auth_url: string }>("/calendar/google/connect");
      window.location.assign(auth_url);
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not start connecting", "error");
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="gcal-title">
      <h2 id="gcal-title" className="panel-title">
        <Icon name="sync" size={20} /> Google Calendar (two-way)
      </h2>
      {result && <p className={result.tone}>{result.text}</p>}
      {!data ? (
        <p className="muted">Checking…</p>
      ) : !data.configured ? (
        <p className="notice">
          Two-way Google Calendar sync is built but not switched on for this server yet: the owner needs to add Google OAuth credentials. Until then, use the private calendar link below
          (read-only).
        </p>
      ) : !data.connected ? (
        <>
          <p className="muted small">
            CharityOS creates its own calendar called “CharityOS” in your Google account and can only see and change that one calendar, never your other calendars. Planned activities
            appear there; moving or deleting them in Google updates CharityOS. Events you add to that calendar in Google can come in as planned activities.
          </p>
          {data.status === "revoked" && <p className="notice">{data.last_error || "Google access was removed. Connect again to resume."}</p>}
          <button type="button" className="button small" disabled={busy || !app.online} onClick={connect}>
            {busy ? "Opening Google…" : "Connect Google Calendar"}
          </button>
        </>
      ) : (
        <>
          <p className={data.status === "error" ? "notice" : "success"}>
            {data.status === "error"
              ? data.last_error
              : `Connected${data.google_email ? ` as ${data.google_email}` : ""}. ${data.last_sync_at ? `Last synced ${formatDate(data.last_sync_at.slice(0, 10))} at ${formatTime(data.last_sync_at, app.user.timezone)}.` : ""}`}
          </p>
          <p className="muted small">
            {data.pending ? `${data.pending} change${data.pending === 1 ? "" : "s"} waiting to send. ` : ""}
            {data.errors ? `${data.errors} event${data.errors === 1 ? "" : "s"} Google refused. ` : ""}
            Google changes come in when you open CharityOS and about every {data.pull_minutes} minutes in the background.
          </p>
          {data.conflicts.length > 0 && (
            <div className="conflicts" role="region" aria-label="Changed in both places">
              <p className="eyebrow">Changed in both places: choose which time to keep</p>
              <ul className="card-list compact">
                {data.conflicts.map((conflict) => (
                  <li key={conflict.id} className="entity-card static">
                    <b>{conflict.title}</b>
                    <dl className="facts">
                      <div>
                        <dt>CharityOS</dt>
                        <dd>{conflict.charityos ? `${formatDate(conflict.charityos.start_at.slice(0, 10))} ${formatTime(conflict.charityos.start_at, app.user.timezone)}–${formatTime(conflict.charityos.end_at, app.user.timezone)}` : "–"}</dd>
                      </div>
                      <div>
                        <dt>Google</dt>
                        <dd>{conflict.google?.start_at && conflict.google.end_at ? `${formatDate(conflict.google.start_at.slice(0, 10))} ${formatTime(conflict.google.start_at, app.user.timezone)}–${formatTime(conflict.google.end_at, app.user.timezone)}` : "–"}</dd>
                      </div>
                    </dl>
                    <div className="action-strip">
                      <button type="button" className="button small" disabled={busy} onClick={() => run(() => post(`/calendar/google/conflicts/${conflict.id}/resolve`, { keep: "charityos" }), "Kept CharityOS's time")}>
                        Keep CharityOS
                      </button>
                      <button type="button" className="button small secondary" disabled={busy} onClick={() => run(() => post(`/calendar/google/conflicts/${conflict.id}/resolve`, { keep: "google" }), "Kept Google's time")}>
                        Keep Google
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Switch
            checked={data.import_new_events}
            onChange={(value) => run(() => post("/calendar/google/settings", { import_new_events: value }), value ? "New Google events will come in" : "New Google events stay in Google")}
            title="Bring events I add in Google into CharityOS"
          />
          <div className="action-strip">
            <button type="button" className="button small" disabled={busy || !app.online} onClick={() => run(() => post("/calendar/google/sync"), "Synced")}>
              {busy ? "Syncing…" : "Sync now"}
            </button>
            <button
              type="button"
              className="button small secondary"
              disabled={busy}
              onClick={() =>
                window.confirm("Disconnect Google Calendar? CharityOS keeps all its records; the CharityOS calendar stays in Google until you delete it there.") &&
                run(() => post("/calendar/google/disconnect"), "Disconnected")
              }
            >
              Disconnect
            </button>
          </div>
        </>
      )}
      <details className="collapsible">
        <summary>How sync works</summary>
        <ul className="muted small">
          <li>Only planned activities sync. Tasks, focus sessions and evidence never change because of the calendar.</li>
          <li>Moving an event in Google moves the planned activity, if it has not started. Once started, CharityOS keeps its time and puts the event back.</li>
          <li>Deleting an event in Google cancels the planned activity; nothing is deleted from CharityOS.</li>
          <li>Finished activities are marked ✓ in Google, skipped ones “Skipped:”.</li>
          <li>If both sides changed before a sync, both versions are kept and you choose here.</li>
          <li>All-day events in Google are left alone; they are dates, not planned blocks.</li>
        </ul>
      </details>
    </section>
  );
}

/** Reflection, monthly review and social notification preferences. */
export function MorePreferences() {
  const app = useApp();
  const prefs = app.prefs;
  async function set(changes: Partial<Preferences>) {
    try {
      app.setPrefs(await api<Preferences>("/preferences", { method: "PATCH", json: changes }));
      app.toast("Saved", "success");
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not save", "error");
    }
  }
  return (
    <section className="panel" aria-labelledby="more-prefs-title">
      <h2 id="more-prefs-title" className="panel-title">
        <Icon name="review" size={20} /> Reflection, reviews and people
      </h2>
      <Switch checked={Boolean(prefs.daily_reflection_reminder_enabled)} onChange={(value) => set({ daily_reflection_reminder_enabled: value })} title="Remind me to reflect each evening" />
      {prefs.daily_reflection_reminder_enabled && (
        <label className="field">
          <span>At</span>
          <input type="time" value={(prefs.daily_reflection_time ?? "21:00").slice(0, 5)} onChange={(e) => set({ daily_reflection_time: e.target.value })} />
        </label>
      )}
      <Switch checked={Boolean(prefs.monthly_review_reminder_enabled)} onChange={(value) => set({ monthly_review_reminder_enabled: value })} title="Remind me to write my monthly review (last day of the month, at the weekly review time)" />
      <Switch checked={prefs.notify_social_push !== false} onChange={(value) => set({ notify_social_push: value })} title="Send kudos, comments and invitations to my phone" />
      <Switch checked={Boolean(prefs.notify_group_checkins)} onChange={(value) => set({ notify_group_checkins: value })} title="Also send group members' check-ins to my phone" />
      <p className="hint">Everything also appears in your in-app inbox under Me.</p>
    </section>
  );
}
