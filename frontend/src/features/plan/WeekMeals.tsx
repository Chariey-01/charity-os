import { useState } from "react";

import { useApp } from "../../app/context";
import { ErrorState, Icon, Loading, ScreenHead, Sheet } from "../../components/ui";
import { addDays, formatDate, weekStart } from "../../lib/time";
import type { Entry } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { EntryList } from "../schedule/views";

const times = { Breakfast: "08:00", Lunch: "13:00", Dinner: "19:00", Snack: "16:00" };
const outing = "Weekly outing";
const label = (date: string) => formatDate(date, { weekday: "short", month: "short", day: "numeric" });

export function WeekMeals() {
  const app = useApp();
  const [offset, setOffset] = useState(0);
  const start = addDays(weekStart(app.today), offset * 7);
  const end = addDays(start, 6);
  const { data, error, reload } = useResource<Entry[]>(`/schedule-entries?start=${start}&end=${end}`);
  const [planning, setPlanning] = useState(false);
  const active = (data ?? []).filter(item => !["cancelled", "rescheduled"].includes(item.status));
  const outings = active.filter(item => item.description === outing && item.local_date >= start && item.local_date <= end);
  const nutrition = app.areas.find(area => area.name === "Nutrition");
  return <section className="screen">
    <ScreenHead eyebrow="Plan" title="Meals and recreation" back={{ href: "#/plan", label: "Plan" }} />
    <nav className="week-nav" aria-label="Meal week">
      <button className="icon-button" aria-label="Previous week" onClick={() => setOffset(offset - 1)}><Icon name="chevronLeft" /></button>
      <b>{label(start)} – {label(end)}</b>
      <button className="icon-button" aria-label="Next week" onClick={() => setOffset(offset + 1)}><Icon name="chevronRight" /></button>
    </nav>
    <a className="text-button" href="#/wellbeing/health">Log water and meals</a>
    {error ? <ErrorState message={error} onRetry={reload} /> : !data ? <Loading label="Loading meal plan" /> : <>
      <section className="panel">
        <h2 className="panel-title">Time for yourself</h2>
        <p className="hint">Choose an outing or leave the weekend free. You can move it or skip it.</p>
        {outings.length ? <EntryList entries={outings} label="Recreation" /> :
          <button className="button small" onClick={() => setPlanning(true)}>Plan an outing</button>}
      </section>
      {Array.from({ length: 7 }, (_, i) => {
        const date = addDays(start, i);
        const meals = active.filter(item => item.local_date === date && Object.keys(times).includes(item.description));
        return <section key={date} className="panel">
          <h2 className="panel-title">{label(date)}</h2>
          {meals.length > 0 && <EntryList entries={meals} label={`Meals for ${date}`} />}
          <div className="chip-row">
            {Object.entries(times).map(([name, time]) =>
              <button key={name} className="chip small" onClick={() => app.openQuickAdd({
                date, start: time, duration: 30, description: name, area: nutrition?.id,
                tracking: "manual",
              })}>+ {name}</button>)}
          </div>
        </section>;
      })}
    </>}
    {planning && <Outing date={end} close={() => setPlanning(false)} />}
  </section>;
}

function Outing({ date, close }: { date: string; close: () => void }) {
  const app = useApp();
  const [location, setLocation] = useState("");
  const [budget, setBudget] = useState("");
  const [activity, setActivity] = useState("");
  return <Sheet title="Plan an outing" onClose={close}>
    <form className="form" onSubmit={event => {
      event.preventDefault();
      close();
      app.openQuickAdd({
        date, title: activity, description: outing, duration: 120, start: "14:00", tracking: "manual",
        area: app.areas.find(area => area.name === "Social")?.id,
        notes: [location.trim(), budget && `Budget · KSh ${budget}`].filter(Boolean).join("\n"),
      });
    }}>
      <label className="field">Activity<input required value={activity} maxLength={200} onChange={e => setActivity(e.target.value)} placeholder="Coffee, dinner or a solo date" /></label>
      <label className="field">Location<input value={location} onChange={e => setLocation(e.target.value)} /></label>
      <label className="field">Budget (KSh)<input type="number" min="0" step="0.01" value={budget} onChange={e => setBudget(e.target.value)} /></label>
      <p className="hint">Starts on Sunday. Adjust the day, duration and notes before saving.</p>
      <button className="button" disabled={!activity.trim()}>Choose time</button>
    </form>
  </Sheet>;
}
