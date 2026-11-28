import { ChangeEvent, FormEvent, useId, useRef, useState } from "react";

import { useApp } from "../app/context";
import { post } from "../lib/api";
import { useSubmit } from "../lib/forms";
import type { Attachment, Evidence } from "../lib/types";
import { ACCEPT_FILES, ACCEPT_IMAGES, formatBytes, uploadFile } from "../lib/upload";
import { formatDate } from "../lib/when";
import { Field, FormActions } from "./forms";
import { Icon } from "./ui";

/** A button that opens the file picker, uploads, and reports progress and errors. */
export function UploadButton({
  label,
  images = false,
  onUploaded,
  className = "button small secondary",
}: {
  label: string;
  images?: boolean;
  onUploaded: (attachment: Attachment) => void;
  className?: string;
}) {
  const app = useApp();
  const input = useRef<HTMLInputElement>(null);
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!app.online) {
      setError("You are offline. Reconnect to upload.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const attachment = await uploadFile(file, { image: images });
      onUploaded(attachment);
      app.toast(images ? "Picture added" : `${attachment.filename} uploaded`, "success");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not upload");
    } finally {
      setBusy(false);
    }
  }

  return (
    <span className="upload">
      <input
        ref={input}
        id={id}
        type="file"
        className="sr-only"
        accept={images ? ACCEPT_IMAGES : ACCEPT_FILES}
        onChange={choose}
        disabled={busy}
      />
      <button type="button" className={className} onClick={() => input.current?.click()} disabled={busy} aria-describedby={error ? `${id}-error` : undefined}>
        <Icon name={images ? "image" : "paperclip"} size={18} /> {busy ? "Uploading…" : label}
      </button>
      {error && (
        <small className="form-error" id={`${id}-error`} role="alert">
          {error}
        </small>
      )}
    </span>
  );
}

export function AttachmentLink({ url, name, image }: { url: string; name: string; image?: boolean }) {
  if (image) {
    return (
      <a href={url} target="_blank" rel="noopener" className="evidence-image">
        <img src={url} alt={name} loading="lazy" />
      </a>
    );
  }
  return (
    <a href={url} className="file-link" download>
      <Icon name="paperclip" size={16} /> {name}
    </a>
  );
}

const KIND_LABEL: Record<Evidence["kind"], string> = {
  note: "Note",
  url: "Link",
  github: "GitHub",
  image: "Photo",
  file: "Document",
};

export function EvidenceList({ items, empty }: { items: Evidence[]; empty?: string }) {
  if (!items.length) return <p className="inline-empty">{empty ?? "No evidence yet."}</p>;
  return (
    <ul className="evidence-list">
      {items.map((item) => (
        <li key={item.id}>
          <span className="tag">{KIND_LABEL[item.kind]}</span>
          <div>
            {item.text && <p className="prewrap">{item.text}</p>}
            {(item.kind === "url" || item.kind === "github") && (
              <a href={item.url} target="_blank" rel="noreferrer noopener">
                {item.url.replace(/^https:\/\//, "")}
              </a>
            )}
            {item.attachment_url && <AttachmentLink url={item.attachment_url} name={item.attachment_name ?? "file"} image={item.kind === "image"} />}
            <small className="muted">{formatDate(item.created_at.slice(0, 10))}</small>
          </div>
        </li>
      ))}
    </ul>
  );
}

type Parent = { goal?: string; milestone?: string; task?: string; roadmap_node?: string };

/** Add a note, link, photo or document as evidence of progress. */
export function EvidenceForm({ parent, onSaved, onCancel }: { parent: Parent; onSaved?: () => void; onCancel: () => void }) {
  const [kind, setKind] = useState<"note" | "url" | "image" | "file">("note");
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [attachment, setAttachment] = useState<Attachment | null>(null);
  const form = useSubmit();

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (kind === "note" && !text.trim()) return form.setFields({ text: "Describe what you did or learnt." });
    if (kind === "url" && !url.startsWith("https://")) return form.setFields({ url: "Use an https:// link." });
    if ((kind === "image" || kind === "file") && !attachment) return form.setFields({ attachment: "Choose a file first." });
    const isGithub = kind === "url" && /^https:\/\/(www\.)?github\.com\//.test(url);
    const body = {
      ...parent,
      kind: isGithub ? "github" : kind,
      text: text.trim(),
      url: kind === "url" ? url : "",
      attachment: kind === "image" || kind === "file" ? attachment?.id : null,
    };
    const saved = await form.run((key) => post("/evidence", body, { idempotencyKey: key }), "Evidence recorded");
    if (saved) onSaved?.();
  }

  return (
    <form className="form evidence-form" onSubmit={submit} noValidate>
      <div className="chip-row" role="radiogroup" aria-label="Evidence type">
        {(["note", "url", "image", "file"] as const).map((value) => (
          <button key={value} type="button" role="radio" aria-checked={kind === value} className="chip small" onClick={() => (setKind(value), setAttachment(null))}>
            {value === "note" ? "Note" : value === "url" ? "Link" : value === "image" ? "Photo" : "Document"}
          </button>
        ))}
      </div>
      {kind === "url" && (
        <Field label="Link" error={form.fields.url}>
          <input type="url" inputMode="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://github.com/…" />
        </Field>
      )}
      {(kind === "image" || kind === "file") && (
        <div className="field">
          <UploadButton label={kind === "image" ? "Choose a photo" : "Choose a document"} images={kind === "image"} onUploaded={setAttachment} />
          {attachment && (
            <small className="hint">
              {attachment.filename} · {formatBytes(attachment.byte_size)}
            </small>
          )}
          {form.fields.attachment && <small className="form-error">{form.fields.attachment}</small>}
        </div>
      )}
      <Field label={kind === "note" ? "What shows progress?" : "Caption"} optional={kind !== "note"} error={form.fields.text}>
        <textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} />
      </Field>
      <FormActions busy={form.busy} error={form.error} submitLabel="Save evidence" onCancel={onCancel} />
    </form>
  );
}

/** Edit a short list of {label, url} links. */
export function LinksEditor({
  value,
  onChange,
  error,
}: {
  value: { label: string; url: string }[];
  onChange: (links: { label: string; url: string }[]) => void;
  error?: string;
}) {
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  const [local, setLocal] = useState("");
  function add() {
    if (!url.startsWith("https://")) {
      setLocal("Use an https:// link.");
      return;
    }
    setLocal("");
    onChange([...value, { label: label.trim() || new URL(url).hostname, url: url.trim() }]);
    setLabel("");
    setUrl("");
  }
  return (
    <fieldset className="field links-editor">
      <legend>
        Supporting links <small className="optional">optional</small>
      </legend>
      {value.length > 0 && (
        <ul className="link-list">
          {value.map((link, index) => (
            <li key={`${link.url}-${index}`} className="link-row">
              <a href={link.url} target="_blank" rel="noreferrer noopener">
                {link.label}
              </a>
              <button type="button" className="text-button" onClick={() => onChange(value.filter((_, i) => i !== index))} aria-label={`Remove ${link.label}`}>
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="field-row">
        <input aria-label="Link label" placeholder="Label" value={label} onChange={(e) => setLabel(e.target.value)} maxLength={80} />
        <input aria-label="Link address" type="url" inputMode="url" placeholder="https://…" value={url} onChange={(e) => setUrl(e.target.value)} />
        <button type="button" className="button small secondary" onClick={add} disabled={!url}>
          Add link
        </button>
      </div>
      {(local || error) && <small className="form-error">{local || error}</small>}
    </fieldset>
  );
}
