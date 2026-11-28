import { FormEvent, ReactNode, useState } from "react";

import { useApp } from "../../app/context";
import { Field, FormActions } from "../../components/forms";
import { EvidenceForm } from "../../components/media";
import { Icon, Meter, Sheet } from "../../components/ui";
import { api, patch, post } from "../../lib/api";
import { useSubmit } from "../../lib/forms";
import type { Competency, LearningNote, Project, RoadmapNode } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { formatDate } from "../../lib/when";

const LEVELS = [
  "Not started",
  "Aware: I know what it is",
  "Practising with help",
  "Competent on my own",
  "Proficient: I can teach or ship it",
];
const SHORT_LEVEL = ["Not started", "Aware", "Practising", "Competent", "Proficient"];
const METHODS: [string, string][] = [
  ["self", "Self-assessment"],
  ["project", "Built a project"],
  ["exercise", "Completed exercises"],
  ["quiz", "Quiz or test"],
  ["peer", "Peer or mentor review"],
  ["certification", "Certification or exam"],
];

export type CompetencySummary = {
  assessed_items: number;
  by_level: number[];
  latest: Record<string, { level: number; assessed_on: string; method: string }>;
};

export function CompetencyBadge({ level }: { level: number | undefined }) {
  if (level === undefined) return null;
  return <span className={`tag level-${level}`}>{SHORT_LEVEL[level]}</span>;
}

export function CompetencyPanel({ summary }: { summary: CompetencySummary | null }) {
  if (!summary || !Array.isArray(summary.by_level)) return null;
  return (
    <section className="panel" aria-labelledby="competency-title">
      <h2 id="competency-title">Competency</h2>
      {summary.assessed_items === 0 ? (
        <p className="inline-empty">
          Progress says what you finished; competency says what you can now do. Assess a stage when you have practised it, ideally with a project or exercise as evidence.
        </p>
      ) : (
        <ul className="bars-list">
          {summary.by_level.map((count, level) => (
            <li key={level}>
              <span>{SHORT_LEVEL[level]}</span>
              <Meter value={count} max={Math.max(summary.assessed_items, 1)} label={`${count} at ${SHORT_LEVEL[level]}`} />
              <small>{count}</small>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function PortfolioPanel({ roadmapId, nodes }: { roadmapId: string; nodes: RoadmapNode[] }) {
  const projects = useResource<Project[]>("/projects");
  const linked = (projects.data ?? []).filter((project) => project.roadmap === roadmapId);
  const title = (id: string | null) => nodes.find((node) => node.id === id)?.title;
  return (
    <section className="panel" aria-labelledby="portfolio-title">
      <h2 id="portfolio-title">Portfolio projects</h2>
      {linked.length === 0 ? (
        <p className="inline-empty">
          Prove a stage by building something. In <a href="#/projects">Projects</a>, edit a project and choose this roadmap (and a stage) under “Portfolio project for roadmap”.
        </p>
      ) : (
        <ul className="link-list">
          {linked.map((project) => (
            <li key={project.id}>
              <a className="link-row" href={`#/projects/${project.id}`}>
                <Icon name="project" size={18} />
                <span>{project.name}</span>
                <small>{title(project.roadmap_node) ?? "Whole roadmap"} · {project.status.replace("_", " ")}</small>
              </a>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function AssessSheet({ node, onClose }: { node: RoadmapNode; onClose: () => void }) {
  const app = useApp();
  const history = useResource<Competency[]>(`/competency?node=${node.id}`);
  const [level, setLevel] = useState<number>(history.data?.[0]?.level ?? 2);
  const [method, setMethod] = useState("self");
  const [score, setScore] = useState("");
  const [note, setNote] = useState("");
  const [evidence, setEvidence] = useState("");
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (evidence && !evidence.startsWith("https://")) return form.setFields({ evidence_url: "Use an https:// link." });
    const saved = await form.run(
      (key) =>
        post("/competency", { node: node.id, level, method, score: score ? Number(score) : null, note, evidence_url: evidence, assessed_on: app.today }, { idempotencyKey: key }),
      "Competency recorded. Earlier assessments are kept as history.",
    );
    if (saved) onClose();
  }
  return (
    <Sheet title={`Assess: ${node.title}`} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <fieldset className="field">
          <legend>What can you do now?</legend>
          <div className="radio-list" role="radiogroup" aria-label="Competency level">
            {LEVELS.map((label, value) => (
              <label key={value} className="check-field">
                <input type="radio" name="level" checked={level === value} onChange={() => setLevel(value)} />
                <span>
                  {value}. {label}
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="field-row">
          <Field label="How you know">
            <select value={method} onChange={(e) => setMethod(e.target.value)}>
              {METHODS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Score" optional hint="If a test gave one (0 to 100).">
            <input type="number" min={0} max={100} value={score} onChange={(e) => setScore(e.target.value)} />
          </Field>
        </div>
        <Field label="Evidence link" optional error={form.fields.evidence_url}>
          <input type="url" inputMode="url" value={evidence} onChange={(e) => setEvidence(e.target.value)} placeholder="https://github.com/…" />
        </Field>
        <Field label="Note" optional>
          <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <FormActions busy={form.busy} error={form.error} submitLabel="Record assessment" onCancel={onClose} />
        {history.data && history.data.length > 0 && (
          <details className="collapsible">
            <summary>History ({history.data.length})</summary>
            <ol className="history-list compact">
              {history.data.map((row) => (
                <li key={row.id}>
                  <b>{formatDate(row.assessed_on)}</b>
                  <span>
                    {SHORT_LEVEL[row.level]} · {METHODS.find(([value]) => value === row.method)?.[1]}
                    {row.score !== null && ` · ${row.score}/100`}
                  </span>
                  {row.note && <p>{row.note}</p>}
                </li>
              ))}
            </ol>
          </details>
        )}
      </form>
    </Sheet>
  );
}

const NOTE_KINDS: [LearningNote["kind"], string][] = [
  ["note", "Note"],
  ["insight", "Insight"],
  ["question", "Open question"],
  ["reflection", "Reflection"],
];

export function NotesSheet({ node, onClose }: { node: RoadmapNode; onClose: () => void }) {
  const notes = useResource<LearningNote[]>(`/learning-notes?node=${node.id}`);
  const [kind, setKind] = useState<LearningNote["kind"]>("note");
  const [body, setBody] = useState("");
  const [editing, setEditing] = useState<LearningNote | null>(null);
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!body.trim()) return form.setFields({ body: "Write the note first." });
    const saved = await form.run(
      (key) => (editing ? patch(`/learning-notes/${editing.id}`, { body }) : post("/learning-notes", { node: node.id, kind, body }, { idempotencyKey: key })),
      editing ? "Note updated. The earlier wording is kept." : "Note saved",
    );
    if (saved) {
      setBody("");
      setEditing(null);
      notes.reload();
    }
  }
  return (
    <Sheet title={`Notes: ${node.title}`} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        {!editing && (
          <div className="chip-row" role="radiogroup" aria-label="Kind of note">
            {NOTE_KINDS.map(([value, label]) => (
              <button key={value} type="button" role="radio" aria-checked={kind === value} className="chip small" onClick={() => setKind(value)}>
                {label}
              </button>
            ))}
          </div>
        )}
        <Field label={editing ? "Edit note" : "New note"} error={form.fields.body}>
          <textarea rows={4} value={body} onChange={(e) => setBody(e.target.value)} />
        </Field>
        <FormActions busy={form.busy} error={form.error} submitLabel={editing ? "Save" : "Add note"} onCancel={editing ? () => (setEditing(null), setBody("")) : onClose} />
      </form>
      {notes.data && notes.data.length > 0 ? (
        <ol className="history-list">
          {notes.data.map((note) => (
            <li key={note.id}>
              <b>{NOTE_KINDS.find(([value]) => value === note.kind)?.[1]}</b>
              <span>
                {formatDate(note.local_date)}
                {note.revisions.length > 0 && ` · edited ${note.revisions.length}×`}
              </span>
              <p className="prewrap">{note.body}</p>
              <button type="button" className="text-button" onClick={() => (setEditing(note), setBody(note.body))}>
                Edit
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="inline-empty">Notes, insights and open questions you write while learning this.</p>
      )}
    </Sheet>
  );
}

export function NodeEvidenceSheet({ node, onClose }: { node: RoadmapNode; onClose: () => void }) {
  return (
    <Sheet title={`Evidence: ${node.title}`} onClose={onClose}>
      <p className="muted">Proof of learning: a repository, a write-up, a certificate, a photo of your notes.</p>
      <EvidenceForm parent={{ roadmap_node: node.id }} onSaved={onClose} onCancel={onClose} />
    </Sheet>
  );
}

type OutlineNode = { title: string; children: OutlineNode[]; resources: string[] };

export function OutlineSheet({ roadmapId, onClose }: { roadmapId: string; onClose: () => void }) {
  const app = useApp();
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<OutlineNode[] | null>(null);
  const form = useSubmit();
  async function check() {
    const result = await form.run(() => post<{ tree: OutlineNode[] }>(`/roadmaps/${roadmapId}/import-outline`, { outline: text, preview: true }));
    if (result) setPreview(result.tree);
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    const result = await form.run(() => post<{ created: number }>(`/roadmaps/${roadmapId}/import-outline`, { outline: text }));
    if (result) {
      app.toast(`Added ${result.created} stages, topics and items`, "success");
      onClose();
    }
  }
  const render = (nodes: OutlineNode[], depth = 0): ReactNode => (
    <ul className={`outline depth-${depth}`}>
      {nodes.map((node, index) => (
        <li key={`${node.title}-${index}`}>
          {node.title}
          {node.resources.length > 0 && <small className="muted"> · {node.resources.length} link{node.resources.length === 1 ? "" : "s"}</small>}
          {node.children.length > 0 && render(node.children, depth + 1)}
        </li>
      ))}
    </ul>
  );
  return (
    <Sheet title="Add from an outline" onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <p className="muted">
          Paste any curriculum: a course syllabus, a game-development path, your own plan. Unindented lines (or lines starting with #) become stages, “- ” lines become topics, indented
          lines become items, and a line that is only an https:// link becomes a resource of the line above.
        </p>
        <Field label="Outline" error={form.fields.outline}>
          <textarea
            rows={10}
            value={text}
            onChange={(e) => (setText(e.target.value), setPreview(null))}
            placeholder={"# Game development\n- Engines\n  - Godot basics\n  https://docs.godotengine.org/\n- Physics\n# Shipping\n- Release on itch.io"}
          />
        </Field>
        {preview && (
          <div className="outline-preview">
            <p className="eyebrow">Preview</p>
            {render(preview)}
          </div>
        )}
        {form.error && <p className="form-error" role="alert">{form.error}</p>}
        <div className="button-row">
          <button type="button" className="button secondary" onClick={check} disabled={!text.trim() || form.busy}>
            Preview
          </button>
          <button className="button" disabled={!preview || form.busy}>
            Add to roadmap
          </button>
        </div>
      </form>
    </Sheet>
  );
}

type Prerequisite = { id: string; node: string; prerequisite: string };

/** Items this one should come after. Next actions skip items whose prerequisites are open. */
export function PrerequisitesSheet({ node, items, onClose }: { node: RoadmapNode; items: RoadmapNode[]; onClose: () => void }) {
  const app = useApp();
  const edges = useResource<Prerequisite[]>("/roadmap-prerequisites");
  const [choice, setChoice] = useState("");
  const form = useSubmit();
  const mine = (Array.isArray(edges.data) ? edges.data : []).filter((edge) => edge.node === node.id);
  const title = (id: string) => items.find((item) => item.id === id)?.title ?? "An item in another roadmap";
  const options = items.filter((item) => item.id !== node.id && !mine.some((edge) => edge.prerequisite === item.id));
  async function add(event: FormEvent) {
    event.preventDefault();
    if (!choice) return;
    const saved = await form.run((key) => post("/roadmap-prerequisites", { node: node.id, prerequisite: choice }, { idempotencyKey: key }), "Prerequisite added");
    if (saved) {
      setChoice("");
      edges.reload();
    }
  }
  async function remove(edge: Prerequisite) {
    try {
      await api(`/roadmap-prerequisites/${edge.id}`, { method: "DELETE" });
      edges.reload();
      app.refresh();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not remove", "error");
    }
  }
  return (
    <Sheet title={`Before “${node.title}”`} onClose={onClose}>
      <div className="form">
        <p className="muted">Items to finish first. “Next actions” waits until these are complete; nothing is ever locked.</p>
        {mine.length === 0 ? (
          <p className="inline-empty">No prerequisites.</p>
        ) : (
          <ul className="link-list">
            {mine.map((edge) => (
              <li key={edge.id} className="link-row">
                <span>{title(edge.prerequisite)}</span>
                <button type="button" className="text-button" onClick={() => remove(edge)} aria-label={`Remove prerequisite ${title(edge.prerequisite)}`}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
        <form className="inline-form" onSubmit={add}>
          <select aria-label="Prerequisite" value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value="">Choose an item…</option>
            {options.map((item) => (
              <option key={item.id} value={item.id}>
                {item.title}
              </option>
            ))}
          </select>
          <button className="button small" disabled={!choice || form.busy || !app.online}>
            Add
          </button>
        </form>
        {form.error && <p className="form-error" role="alert">{form.error}</p>}
      </div>
    </Sheet>
  );
}
