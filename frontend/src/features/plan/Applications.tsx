import { FormEvent, useState } from "react";

import { useApp } from "../../app/context";
import { Field, FormActions } from "../../components/forms";
import { ErrorState, Loading, ScreenHead, Sheet } from "../../components/ui";
import { patch, post } from "../../lib/api";
import { useSubmit } from "../../lib/forms";
import { useResource } from "../../lib/useResource";

const stages = ["Saved", "Researching", "Preparing", "Applied", "Assessment", "Interview", "Offer", "Rejected", "Withdrawn"];
const dates = { deadline: "Deadline", submitted: "Submitted", follow_up: "Follow-up", interview: "Interview" };
const dateKeys = Object.keys(dates) as (keyof typeof dates)[];
type Application = { id?: string; company: string; title: string; link: string; status: string; notes: string }
  & Record<keyof typeof dates, string | null>;
const blank: Application = { company: "", title: "", link: "", status: "saved", notes: "", deadline: null, submitted: null, follow_up: null, interview: null };

export function Applications() {
  const app = useApp();
  const { data, error, reload } = useResource<Application[]>("/applications");
  const [editing, setEditing] = useState<Application | null>(null);
  return <section className="screen">
    <ScreenHead eyebrow="Plan" title="Job applications" back={{ href: "#/plan", label: "Plan" }} />
    <button className="button" onClick={() => setEditing(blank)}>Add opportunity</button>
    {error ? <ErrorState message={error} onRetry={reload} /> : !data ? <Loading label="Loading applications" /> :
      data.length === 0 ? <p className="hint">Save a role to track your next step.</p> :
      data.map(job => <article className="panel" key={job.id}>
        <span className="tag">{stages.find(stage => stage.toLowerCase() === job.status)}</span>
        <h2 className="panel-title">{job.title} · {job.company}</h2>
        {dateKeys.map(key => job[key] && <p key={key}>{dates[key]} · {job[key]}</p>)}
        {job.link && <a className="text-button" href={job.link} target="_blank" rel="noreferrer">Open listing</a>}
        {job.notes && <p className="note">{job.notes}</p>}
        <div className="button-row">
          <button className="button secondary small" onClick={() => setEditing(job)}>Edit application</button>
          <button className="button small" onClick={() => app.openQuickAdd({
            title: (job.interview ? "Interview" : "Follow up") + " · " + job.company,
            date: job.interview || job.follow_up || job.deadline || app.today,
            start: "09:00", fixed: !!job.interview,
          })}>Schedule {job.interview ? "interview" : "follow-up"}</button>
        </div>
      </article>)}
    {editing && <ApplicationSheet job={editing} close={() => setEditing(null)} />}
  </section>;
}

function ApplicationSheet({ job, close }: { job: Application; close: () => void }) {
  const [draft, set] = useState(job);
  const form = useSubmit();
  async function save(event: FormEvent) {
    event.preventDefault();
    const saved = await form.run(key => job.id ? patch<Application>(`/applications/${job.id}`, draft)
      : post<Application>("/applications", draft, { idempotencyKey: key }), "Application saved");
    if (saved) close();
  }
  return <Sheet title={job.id ? "Edit application" : "Add opportunity"} onClose={close}>
    <form className="form" onSubmit={save}>
      <Field label="Company"><input required maxLength={160} value={draft.company} onChange={e => set({ ...draft, company: e.target.value })} /></Field>
      <Field label="Job title"><input required maxLength={160} value={draft.title} onChange={e => set({ ...draft, title: e.target.value })} /></Field>
      <Field label="Listing link" optional><input type="url" maxLength={1000} value={draft.link} onChange={e => set({ ...draft, link: e.target.value })} /></Field>
      <Field label="Stage"><select value={draft.status} onChange={e => set({ ...draft, status: e.target.value })}>
        {stages.map(stage => <option value={stage.toLowerCase()} key={stage}>{stage}</option>)}
      </select></Field>
      {dateKeys.map(key => <Field key={key} label={dates[key]} optional>
        <input type="date" value={draft[key] ?? ""} onChange={e => set({ ...draft, [key]: e.target.value || null })} />
      </Field>)}
      <Field label="Notes" optional><textarea rows={3} value={draft.notes} onChange={e => set({ ...draft, notes: e.target.value })} /></Field>
      <FormActions busy={form.busy} error={form.error} onCancel={close} submitLabel="Save application" />
    </form>
  </Sheet>;
}
