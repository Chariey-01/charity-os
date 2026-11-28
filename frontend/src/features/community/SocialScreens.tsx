import { FormEvent, useState } from "react";

import { useApp } from "../../app/context";
import type { Route } from "../../app/router";
import { Field, FormActions } from "../../components/forms";
import { EmptyState, ErrorState, Icon, Loading, Meter, ScreenHead, Segmented, Sheet } from "../../components/ui";
import { post } from "../../lib/api";
import { useSubmit } from "../../lib/forms";
import { addDays } from "../../lib/time";
import type { AppNotification, FeedPost, GroupOverview, GroupSummary } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { formatDate } from "../../lib/when";

export function CommunityScreen({ route }: { route: Route }) {
  const section = route.path[1];
  if (section === "groups" && route.path[2]) return <GroupDetail id={route.path[2]} />;
  if (section === "join") return <JoinGroup code={route.params.get("code") ?? ""} />;
  return <CommunityHome tab={section === "groups" ? "groups" : "feed"} highlight={route.params.get("post")} />;
}

function CommunityHome({ tab, highlight }: { tab: "feed" | "groups"; highlight: string | null }) {
  const app = useApp();
  return (
    <section className="screen" aria-labelledby="community-title">
      <ScreenHead
        eyebrow="Me · Community"
        title="Community"
        lead="Optional and private by default. Only what you choose to share is seen, and only by your partners or the group you post to."
        back={{ href: "#/me", label: "Me" }}
      />
      <Segmented
        label="Community section"
        value={tab}
        options={[
          { value: "feed", label: "Feed" },
          { value: "groups", label: "Group challenges" },
        ]}
        onChange={(value) => app.navigate(value === "feed" ? "#/community" : "#/community/groups")}
      />
      {tab === "feed" ? <Feed highlight={highlight} /> : <Groups />}
    </section>
  );
}

function Feed({ highlight }: { highlight: string | null }) {
  const { data, error, reload } = useResource<{ posts: FeedPost[]; next_before: string | null }>("/feed");
  const [sharing, setSharing] = useState(false);
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading the feed" />;
  return (
    <>
      <div className="action-strip">
        <button type="button" className="button small" onClick={() => setSharing(true)}>
          <Icon name="sparkle" size={18} /> Share an update
        </button>
        <a className="button small secondary" href="#/partners">
          <Icon name="lock" size={18} /> Partners and privacy
        </a>
      </div>
      {data.posts.length === 0 ? (
        <EmptyState
          icon="people"
          title="Nothing shared yet"
          body="When your accountability partners or group members share progress, it appears here. Share your own from a goal, a challenge, or with the button above."
        />
      ) : (
        <ul className="card-list feed">
          {data.posts.map((post) => (
            <li key={post.id}>
              <PostCard post={post} expanded={post.id === highlight} onChange={reload} />
            </li>
          ))}
        </ul>
      )}
      {sharing && <ShareSheet onClose={() => (setSharing(false), reload())} />}
    </>
  );
}

export function PostCard({ post, expanded = false, onChange }: { post: FeedPost; expanded?: boolean; onChange: () => void }) {
  const app = useApp();
  const [open, setOpen] = useState(expanded);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [current, setCurrent] = useState(post);

  async function act(path: string, body: unknown = {}) {
    setBusy(true);
    try {
      setCurrent(await post_(`/posts/${current.id}/${path}`, body));
      onChange();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not update", "error");
    } finally {
      setBusy(false);
    }
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!comment.trim()) return;
    await act("comments", { body: comment.trim() });
    setComment("");
    setOpen(true);
  }
  async function hide(id: string) {
    try {
      setCurrent(await post_(`/comments/${id}/hide`));
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not hide", "error");
    }
  }
  const snapshot = current.snapshot as { type?: string; progress?: number | null; milestones_done?: number; milestones_total?: number; days?: number; day?: number };
  return (
    <article className={`entity-card static post ${current.kind}`} aria-label={`${current.author}: ${current.title}`}>
      <div className="entity-card-top">
        <span className="eyebrow">
          {current.mine ? "You" : current.author} · {current.group ? current.group.name : "partners"} · {formatDate(current.created_at.slice(0, 10))}
        </span>
        {current.kind === "achievement" && <span className="tag success">Achievement</span>}
      </div>
      <h2>{current.title}</h2>
      {current.body && <p className="prewrap">{current.body}</p>}
      {snapshot.type === "goal" && typeof snapshot.progress === "number" && (
        <Meter value={Math.round(snapshot.progress * 100)} max={100} label={`Progress when shared: ${Math.round(snapshot.progress * 100)}%`} />
      )}
      {snapshot.type === "goal" && snapshot.milestones_total ? (
        <p className="muted small">
          {snapshot.milestones_done} of {snapshot.milestones_total} milestones when shared
        </p>
      ) : null}
      <div className="post-actions">
        {!current.mine && (
          <button type="button" className={`chip small ${current.gave_kudos ? "active" : ""}`} aria-pressed={current.gave_kudos} disabled={busy} onClick={() => act("kudos", current.gave_kudos ? { remove: true } : {})}>
            <Icon name="thumb" size={16} /> Kudos {current.kudos > 0 && current.kudos}
          </button>
        )}
        {current.mine && current.kudos > 0 && (
          <span className="muted small">
            <Icon name="thumb" size={14} /> {current.kudos_by.join(", ")}
          </span>
        )}
        <button type="button" className="chip small" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Icon name="comment" size={16} /> {current.comments_total ? `${current.comments_total} ${current.comments_total === 1 ? "comment" : "comments"}` : "Comment"}
        </button>
        {current.mine && !current.archived && (
          <button type="button" className="text-button" disabled={busy} onClick={() => window.confirm("Remove this post for everyone? It stays visible to you.") && act("archive")}>
            Remove
          </button>
        )}
      </div>
      {open && (
        <div className="comments">
          {current.comments.length === 0 && <p className="inline-empty">No comments yet.</p>}
          <ul>
            {current.comments.map((row) => (
              <li key={row.id}>
                <b>{row.mine ? "You" : row.author}</b> {row.body}
                {row.can_hide && (
                  <button type="button" className="text-button" onClick={() => hide(row.id)} aria-label={`Hide comment by ${row.author}`}>
                    Hide
                  </button>
                )}
              </li>
            ))}
          </ul>
          <form className="inline-form" onSubmit={submit}>
            <input aria-label="Write a comment" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={1000} placeholder="Encourage, ask, congratulate…" />
            <button className="button small" disabled={busy || !comment.trim() || !app.online}>
              Send
            </button>
          </form>
        </div>
      )}
    </article>
  );
}

const post_ = <T,>(path: string, body: unknown = {}) => post<T>(path, body) as Promise<T & FeedPost>;

/** Share progress with partners or a group. Shares a snapshot, never a live record. */
export function ShareSheet({
  subject,
  defaultTitle = "",
  onClose,
}: {
  subject?: { type: string; id: string; label: string };
  defaultTitle?: string;
  onClose: () => void;
}) {
  const groups = useResource<GroupSummary[]>("/groups");
  const [audience, setAudience] = useState("partners");
  const [title, setTitle] = useState(defaultTitle);
  const [body, setBody] = useState("");
  const [kind, setKind] = useState<"update" | "achievement">("update");
  const form = useSubmit();
  const active = (groups.data ?? []).filter((group) => group.membership === "active" && group.status === "active");
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!subject && !title.trim()) return form.setFields({ title: "Give your update a title." });
    const [type, group] = audience.split(":");
    const saved = await form.run(
      (key) =>
        post(
          "/posts",
          {
            audience: type,
            group: group ?? null,
            title: title.trim(),
            body,
            kind,
            subject_type: subject?.type ?? "",
            subject_id: subject?.id ?? null,
          },
          { idempotencyKey: key },
        ),
      "Shared",
    );
    if (saved) onClose();
  }
  return (
    <Sheet title="Share" onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        {subject && (
          <p className="muted">
            Sharing a snapshot of “{subject.label}” as it is now. Later changes, notes and private details are never shared.
          </p>
        )}
        <Field label="Who sees it" error={form.fields.audience || form.fields.group}>
          <select value={audience} onChange={(e) => setAudience(e.target.value)}>
            <option value="partners">My accountability partners</option>
            {active.map((group) => (
              <option key={group.id} value={`group:${group.id}`}>
                Group: {group.name}
              </option>
            ))}
          </select>
        </Field>
        <div className="chip-row" role="radiogroup" aria-label="Kind of post">
          {(["update", "achievement"] as const).map((value) => (
            <button key={value} type="button" role="radio" aria-checked={kind === value} className="chip small" onClick={() => setKind(value)}>
              {value === "update" ? "Progress update" : "Achievement"}
            </button>
          ))}
        </div>
        <Field label="Title" optional={Boolean(subject)} error={form.fields.title}>
          <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder={subject?.label} />
        </Field>
        <Field label="Message" optional>
          <textarea rows={3} value={body} onChange={(e) => setBody(e.target.value)} />
        </Field>
        <FormActions busy={form.busy} error={form.error} submitLabel="Share" onCancel={onClose} />
      </form>
    </Sheet>
  );
}

function Groups() {
  const { data, error, reload } = useResource<GroupSummary[]>("/groups");
  const [creating, setCreating] = useState(false);
  const app = useApp();
  async function respond(group: GroupSummary, accept: boolean) {
    try {
      await post(`/groups/${group.id}/respond`, { accept });
      app.toast(accept ? "You joined" : "Declined", "success");
      reload();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not respond", "error");
    }
  }
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading groups" />;
  const invites = data.filter((group) => group.membership === "invited");
  const mine = data.filter((group) => group.membership === "active");
  return (
    <>
      <div className="action-strip">
        <button type="button" className="button small" onClick={() => setCreating(true)}>
          <Icon name="plus" size={18} /> Start a group challenge
        </button>
      </div>
      {invites.length > 0 && (
        <section className="panel" aria-labelledby="invites-title">
          <h2 id="invites-title">Invitations</h2>
          <ul className="link-list">
            {invites.map((group) => (
              <li key={group.id} className="link-row">
                <span>
                  <b>{group.name}</b>
                  <small className="muted"> from {group.invited_by ?? "the organiser"}</small>
                </span>
                <button type="button" className="button small" onClick={() => respond(group, true)}>
                  Join
                </button>
                <button type="button" className="text-button" onClick={() => respond(group, false)}>
                  Decline
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {mine.length === 0 ? (
        <EmptyState
          icon="challenge"
          title="No group challenges"
          body="Start one and invite friends by email or with a join link. Everyone checks in for themselves; members see check-ins and posts, never your private records."
        />
      ) : (
        <ul className="card-list">
          {mine.map((group) => (
            <li key={group.id}>
              <a className="entity-card" href={`#/community/groups/${group.id}`}>
                <span className="eyebrow">
                  {group.role === "organiser" ? "You organise" : "Taking part"} · {group.members} {group.members === 1 ? "member" : "members"}
                </span>
                <h2>{group.name}</h2>
                <p className="entity-meta">
                  <span>
                    {formatDate(group.start_date)} – {formatDate(group.end_date)}
                  </span>
                  {group.status !== "active" && <span>{group.status}</span>}
                </p>
              </a>
            </li>
          ))}
        </ul>
      )}
      {creating && <GroupSheet onClose={() => (setCreating(false), reload())} />}
    </>
  );
}

function GroupSheet({ onClose }: { onClose: () => void }) {
  const app = useApp();
  const [draft, setDraft] = useState({ name: "", description: "", start_date: app.today, end_date: addDays(app.today, 29), days_per_week: "7" });
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft.name.trim()) return form.setFields({ name: "Name the challenge." });
    const saved = await form.run((key) => post<GroupOverview>("/groups", { ...draft, days_per_week: Number(draft.days_per_week) }, { idempotencyKey: key }), "Group challenge created");
    if (saved) {
      onClose();
      app.navigate(`#/community/groups/${saved.id}`);
    }
  }
  return (
    <Sheet title="New group challenge" onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <Field label="Name" error={form.fields.name}>
          <input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} maxLength={120} placeholder="e.g. 30 days of Python" />
        </Field>
        <Field label="What everyone commits to" optional>
          <textarea rows={2} value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
        </Field>
        <div className="field-row three">
          <Field label="Starts">
            <input type="date" value={draft.start_date} onChange={(e) => setDraft({ ...draft, start_date: e.target.value })} />
          </Field>
          <Field label="Ends" error={form.fields.end_date}>
            <input type="date" value={draft.end_date} onChange={(e) => setDraft({ ...draft, end_date: e.target.value })} />
          </Field>
          <Field label="Days a week">
            <select value={draft.days_per_week} onChange={(e) => setDraft({ ...draft, days_per_week: e.target.value })}>
              {[7, 6, 5, 4, 3, 2, 1].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <FormActions busy={form.busy} error={form.error} submitLabel="Create" onCancel={onClose} />
      </form>
    </Sheet>
  );
}

function GroupDetail({ id }: { id: string }) {
  const app = useApp();
  const { data, error, reload } = useResource<GroupOverview>(`/groups/${id}`);
  const [note, setNote] = useState("");
  const [email, setEmail] = useState("");
  const [link, setLink] = useState("");
  const [sharing, setSharing] = useState(false);
  const form = useSubmit();
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading group" />;
  if (!data.members) {
    return (
      <section className="screen">
        <ScreenHead eyebrow="Group challenge" title={data.name} lead={data.description} back={{ href: "#/community/groups", label: "Groups" }} />
        <p className="notice">You have been invited. Join to see members and check in.</p>
        <button type="button" className="button" onClick={async () => (await post(`/groups/${id}/respond`, { accept: true }), reload())}>
          Join
        </button>
      </section>
    );
  }
  const organiser = data.role === "organiser";
  const canCheckIn = data.status === "active" && data.start_date <= app.today && app.today <= data.end_date;

  async function checkIn(event: FormEvent) {
    event.preventDefault();
    const saved = await form.run(() => post(`/groups/${id}/checkin`, { note }), "Checked in");
    if (saved) {
      setNote("");
      reload();
    }
  }
  async function invite(event: FormEvent) {
    event.preventDefault();
    const saved = await form.run(() => post(`/groups/${id}/invite`, { email }), "Invitation sent");
    if (saved) {
      setEmail("");
      reload();
    }
  }
  async function makeLink(enabled: boolean) {
    try {
      const result = await post<{ path: string | null }>(`/groups/${id}/join-link`, { enabled });
      setLink(result.path ? `${window.location.origin}${result.path}` : "");
      app.toast(enabled ? "New join link created. Older links stop working." : "Join link turned off", "success");
      reload();
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not update", "error");
    }
  }
  async function leave() {
    if (!window.confirm(`Leave “${data!.name}”? Your check-ins stay with the group.`)) return;
    try {
      await post(`/groups/${id}/leave`);
      app.navigate("#/community/groups");
    } catch (err) {
      app.toast(err instanceof Error ? err.message : "Could not leave", "error");
    }
  }

  return (
    <section className="screen" aria-labelledby="group-title">
      <ScreenHead eyebrow={`Group challenge · ${organiser ? "you organise" : "taking part"}`} title={data.name} lead={data.description || undefined} back={{ href: "#/community/groups", label: "Groups" }} />
      <section className="panel">
        <p className="muted">
          {formatDate(data.start_date)} – {formatDate(data.end_date)} · {data.days_per_week === 7 ? "every day" : `${data.days_per_week} days a week`}
        </p>
        <Meter value={Math.min(data.days_elapsed, data.total_days)} max={data.total_days} label={`Day ${data.days_elapsed} of ${data.total_days}`} />
        {canCheckIn &&
          (data.checked_in_today ? (
            <p className="notice success-notice">You checked in today.</p>
          ) : (
            <form className="checkin-form" onSubmit={checkIn}>
              <label className="field">
                <span>
                  Note to the group <small className="optional">optional</small>
                </span>
                <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="What did you do today?" />
              </label>
              <button className="button" disabled={form.busy || !app.online}>
                <Icon name="check" size={18} /> Check in
              </button>
            </form>
          ))}
        {form.error && <p className="form-error" role="alert">{form.error}</p>}
      </section>

      <section className="panel" aria-labelledby="members-title">
        <h2 id="members-title">Members</h2>
        <p className="hint">Listed by name, never ranked.</p>
        <ul className="link-list">
          {data.members.map((member) => (
            <li key={member.name} className="link-row">
              <span>
                {member.me ? "You" : member.name}
                {member.role === "organiser" && <small className="muted"> · organiser</small>}
                {member.status === "invited" && <small className="muted"> · invited</small>}
              </span>
              <small>
                {member.checkins} check-in{member.checkins === 1 ? "" : "s"} · {member.this_week} this week
              </small>
            </li>
          ))}
        </ul>
        {organiser && (
          <>
            <form className="inline-form" onSubmit={invite}>
              <input aria-label="Invite by email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="friend@example.com" />
              <button className="button small" disabled={!email || form.busy}>
                Invite
              </button>
            </form>
            <div className="action-strip">
              <button type="button" className="button small secondary" onClick={() => makeLink(true)}>
                <Icon name="link" size={18} /> {data.join_link_enabled ? "New join link" : "Create join link"}
              </button>
              {data.join_link_enabled && (
                <button type="button" className="button small secondary" onClick={() => makeLink(false)}>
                  Turn off link
                </button>
              )}
            </div>
            {link && (
              <p className="notice">
                Send this privately; anyone with it can join: <code className="break">{link}</code>
              </p>
            )}
          </>
        )}
      </section>

      <section className="panel" aria-labelledby="group-feed">
        <div className="group-head">
          <h2 id="group-feed">Group feed</h2>
          <button type="button" className="text-button" onClick={() => setSharing(true)}>
            Post an update
          </button>
        </div>
        {data.feed.length === 0 ? (
          <p className="inline-empty">Check-ins and updates appear here.</p>
        ) : (
          <ul className="card-list feed">
            {data.feed.map((post) => (
              <li key={post.id}>
                <PostCard post={post} onChange={reload} />
              </li>
            ))}
          </ul>
        )}
      </section>
      <div className="button-row">
        <button type="button" className="button secondary danger-text" onClick={leave}>
          Leave group
        </button>
        {organiser && data.status === "active" && (
          <button
            type="button"
            className="button secondary"
            onClick={async () => {
              if (!window.confirm("Mark this group challenge as completed for everyone?")) return;
              await post(`/groups/${id}/status`, { status: "completed" }).catch((err) => app.toast(err.message, "error"));
              reload();
            }}
          >
            Complete for everyone
          </button>
        )}
      </div>
      {sharing && <GroupShareSheet group={data} onClose={() => (setSharing(false), reload())} />}
    </section>
  );
}

function GroupShareSheet({ group, onClose }: { group: GroupOverview; onClose: () => void }) {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const form = useSubmit();
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return form.setFields({ title: "Give your update a title." });
    const saved = await form.run((key) => post("/posts", { audience: "group", group: group.id, title, body }, { idempotencyKey: key }), "Posted to the group");
    if (saved) onClose();
  }
  return (
    <Sheet title={`Post to ${group.name}`} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        <Field label="Title" error={form.fields.title}>
          <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
        </Field>
        <Field label="Message" optional>
          <textarea rows={3} value={body} onChange={(e) => setBody(e.target.value)} />
        </Field>
        <FormActions busy={form.busy} error={form.error} submitLabel="Post" onCancel={onClose} />
      </form>
    </Sheet>
  );
}

function JoinGroup({ code }: { code: string }) {
  const app = useApp();
  const form = useSubmit();
  async function join() {
    const joined = await form.run(() => post<{ id: string; name: string }>("/groups/join", { code }), "You joined the group");
    if (joined) app.navigate(`#/community/groups/${joined.id}`);
  }
  return (
    <section className="screen" aria-labelledby="join-title">
      <ScreenHead eyebrow="Group challenge" title="Join a group challenge" back={{ href: "#/community/groups", label: "Groups" }} />
      <p>Members will see your name, the days you check in and what you post to the group. Nothing else from CharityOS is shared.</p>
      {form.error && <p className="form-error" role="alert">{form.error}</p>}
      <button type="button" className="button" onClick={join} disabled={!code || form.busy}>
        {form.busy ? "Joining…" : "Join"}
      </button>
    </section>
  );
}

export function NotificationsScreen() {
  const app = useApp();
  const { data, error, reload } = useResource<{ unread: number; items: AppNotification[] }>("/notifications");
  async function markAll() {
    await post("/notifications/read", {}).catch(() => undefined);
    reload();
  }
  async function open(item: AppNotification) {
    if (!item.read) await post("/notifications/read", { ids: [item.id] }).catch(() => undefined);
    if (item.link) app.navigate(item.link);
    else reload();
  }
  return (
    <section className="screen" aria-labelledby="notifications-title">
      <ScreenHead
        eyebrow="Me · Inbox"
        title="Notifications"
        lead="Kudos, comments, invitations and calendar questions. Choose which also reach your phone in Reminders and calendar."
        back={{ href: "#/me", label: "Me" }}
        action={
          data && data.unread > 0 ? (
            <button type="button" className="button small secondary" onClick={markAll}>
              Mark all read
            </button>
          ) : undefined
        }
      />
      {error ? (
        <ErrorState message={error} onRetry={reload} />
      ) : !data ? (
        <Loading label="Loading notifications" />
      ) : data.items.length === 0 ? (
        <EmptyState icon="inbox" title="All quiet" body="When someone cheers, comments or invites you, it appears here." />
      ) : (
        <ul className="link-list notifications">
          {data.items.map((item) => (
            <li key={item.id}>
              <button type="button" className={`link-row ${item.read ? "" : "unread"}`} onClick={() => open(item)}>
                {!item.read && <span className="live-dot" aria-label="Unread" />}
                <span>
                  <b>{item.title}</b>
                  {item.body && <small className="muted"> {item.body}</small>}
                </span>
                <small>{formatDate(item.created_at.slice(0, 10))}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
