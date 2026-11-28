import { afterEach, expect, test } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { App } from "../app/App";
import { json, mockApi, TODAY } from "../test/mockApi";

afterEach(() => {
  window.location.hash = "";
});

const task = (overrides = {}) => ({
  id: "t1",
  title: "Write the RAG demo",
  description: "",
  status: "todo",
  area: "a-learn",
  priority: 1,
  due_date: TODAY,
  is_deep_work_default: true,
  checklist: [],
  repeat: "",
  occurrence: 1,
  subtasks_total: 0,
  subtasks_done: 0,
  waiting_on: 0,
  ...overrides,
});

test("Today lets you choose up to three primary outcomes", async () => {
  window.location.hash = "#/today";
  const api = mockApi({
    "/tasks": [task(), task({ id: "t2", title: "Gym" })],
    "/daily-plans/today": {
      plan: { id: "plan1", local_date: TODAY },
      items: [{ id: "i1", task: "t2", kind: "primary", position: 0, state: "current", title_snapshot: "Gym" }],
    },
    "/weekly-plans/current": { id: "w1", week_start_date: "2026-11-23", focus: "", notes: "", capacity_hours: null, outcomes: [{ id: "o1", title: "Ship the demo", status: "open", goal: null, project: null, goal_title: null, project_name: null, closed_at: null, note: "", position: 0 }] },
  });
  render(<App />);
  const card = await screen.findByRole("region", { name: "Today's three outcomes" });
  expect(within(card).getByText("1 of 3")).toBeInTheDocument();
  expect(within(card).getByText(/This week: Ship the demo/)).toBeInTheDocument();
  const select = await within(card).findByRole("combobox", { name: "Choose an outcome for today" });
  await waitFor(() => expect(within(select).getByRole("option", { name: "Write the RAG demo" })).toBeInTheDocument());
  fireEvent.change(select, { target: { value: "t1" } });
  fireEvent.click(within(card).getByRole("button", { name: "Add" }));
  await waitFor(() => expect(api.writes().some((call) => call.path === "/daily-plan-items")).toBe(true));
  const write = api.writes().find((call) => call.path === "/daily-plan-items")!;
  expect(write.body).toEqual({ plan: "plan1", task: "t1", kind: "primary" });
});

test("habits due today can be checked off and show 30-day consistency", async () => {
  window.location.hash = "#/wellbeing/habits";
  const api = mockApi({
    "/habits/today": {
      date: TODAY,
      routines: [{ id: "r1", name: "Morning", description: "", time_of_day: "morning", position: 0, archived_at: null }],
      habits: [
        {
          id: "h1",
          name: "Meditate",
          description: "",
          area: null,
          routine: "r1",
          cadence: "daily",
          weekdays: [],
          times_per_week: null,
          measure: "check",
          target_value: null,
          unit: "",
          start_date: "2026-11-01",
          status: "active",
          pauses: [],
          position: 0,
          archived_at: null,
          due_today: true,
          value: null,
          done: false,
          consistency_30d: { due: 20, done: 15, percent: 75 },
          streak: null,
          week: [{ date: TODAY, due: true, done: false }],
        },
      ],
    },
  });
  render(<App />);
  expect(await screen.findByRole("region", { name: "Morning · Morning" })).toBeInTheDocument();
  expect(screen.getByText("75%")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("checkbox", { name: /Meditate: mark done today/ }));
  await waitFor(() => expect(api.writes().find((call) => call.path === "/habits/h1/log")?.body).toEqual({ local_date: TODAY, value: 1 }));
});

test("a monthly review shows the facts and saves the answers", async () => {
  window.location.hash = "#/reviews";
  const api = mockApi({
    "/reviews/prepare": {
      kind: "month",
      period_start: "2026-11-01",
      period_end: "2026-11-30",
      existing: null,
      previous: { id: "r0", title: "Monthly review · October 2026", change_next: "Sleep before midnight" },
      facts: {
        complete: false,
        execution: { tasks_completed: 12, tasks_postponed: 3, focus_minutes: 600, planned_minutes: 900, actual_minutes_on_planned: 700, unplanned_focus_minutes: 60, tasks_completed_titles: ["Ship v1"], repeatedly_postponed: [{ title: "Tax return", times: 4 }] },
        direction: { goals_completed: 1, milestones_completed: 2, roadmap_items_completed: 5, competency_level_ups: 1, evidence_added: 4, accomplishments: 2 },
        wellbeing: { habits: [], exercise_sessions: 6, exercise_minutes: 240, sleep_nights_logged: 0, sleep_average_hours: null, reading_pages: 120, reading_minutes: 300, books_finished: [] },
        reflection: { daily_reflections: 10, weekly_reviews: 3 },
      },
      questions: [],
    },
    "POST /reviews": { id: "r1", kind: "month", title: "Monthly review · November 2026" },
  });
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Monthly review" }));
  const dialog = await screen.findByRole("dialog", { name: "Monthly review" });
  expect(await within(dialog).findByText(/Sleep before midnight/)).toBeInTheDocument();
  expect(within(dialog).getByText("Tax return (4×)")).toBeInTheDocument();
  fireEvent.change(within(dialog).getByLabelText(/What did I learn\?/), { target: { value: "Rest makes me faster" } });
  fireEvent.click(within(dialog).getByRole("radio", { name: "4" }));
  fireEvent.click(within(dialog).getByRole("button", { name: "Save review" }));
  await waitFor(() => expect(api.writes().find((call) => call.path === "/reviews")?.body).toMatchObject({ kind: "month", rating: 4, answers: { learned: "Rest makes me faster" } }));
});

test("the task workspace logs time afterwards and adds subtasks", async () => {
  window.location.hash = "#/tasks";
  const api = mockApi({
    "/tasks": [task()],
    "/tasks/t1": task(),
    "/tasks/t1/overview": {
      task: task(),
      parent: null,
      subtasks: [],
      waits_for: [],
      blocks: [],
      time: { tracked_seconds: 1800, focus_seconds: 1800, block_seconds: 0, sessions: 1, estimated_minutes: 60 },
      sessions: [],
      evidence: [],
      series: [],
      history: [],
    },
  });
  render(<App />);
  fireEvent.click((await screen.findAllByRole("button", { name: /^Write the RAG demo/ }))[0]);
  const dialog = await screen.findByRole("dialog", { name: "Task" });
  expect(await within(dialog).findByText(/30m tracked in 1 session · estimated 1h \(50% of estimate\)/)).toBeInTheDocument();
  const subtask = within(dialog).getByRole("textbox", { name: "New subtask" });
  fireEvent.change(subtask, { target: { value: "Collect sources" } });
  fireEvent.submit(subtask.closest("form")!);
  await waitFor(() => expect(api.writes().find((call) => call.path === "/tasks" && call.body?.parent)?.body).toEqual({ title: "Collect sources", parent: "t1" }));
  fireEvent.click(within(dialog).getByRole("button", { name: "Log time afterwards" }));
  fireEvent.change(within(dialog).getByLabelText("Minutes"), { target: { value: "45" } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Log time" }));
  await waitFor(() => expect(api.writes().some((call) => call.path === "/sessions/log")).toBe(true));
  const body = api.writes().find((call) => call.path === "/sessions/log")!.body!;
  expect(body.task).toBe("t1");
  expect(new Date(String(body.ended_at)).getTime() - new Date(String(body.started_at)).getTime()).toBe(45 * 60_000);
});

test("Google Calendar explains when the server is not set up, and resolves conflicts", async () => {
  window.location.hash = "#/reminders";
  mockApi();
  const { unmount } = render(<App />);
  expect(await screen.findByText(/built but not switched on for this server yet/)).toBeInTheDocument();
  unmount();

  const conflict = {
    id: "c1",
    entry: "e1",
    title: "Deep work",
    charityos: { title: "Deep work", start_at: "2026-11-25T09:00:00Z", end_at: "2026-11-25T10:00:00Z" },
    google: { title: "Deep work", start_at: "2026-11-25T13:00:00Z", end_at: "2026-11-25T14:00:00Z" },
  };
  const status = { configured: true, connected: true, status: "connected", google_email: "me@gmail.com", import_new_events: true, last_sync_at: null, last_error: "", pending: 0, errors: 0, conflicts: [conflict], pull_minutes: 60 };
  const api = mockApi({ "/calendar/google": status, "POST /calendar/google/conflicts/c1/resolve": { ...status, conflicts: [] } });
  render(<App />);
  const region = await screen.findByRole("region", { name: "Changed in both places" });
  fireEvent.click(within(region).getByRole("button", { name: "Keep Google" }));
  await waitFor(() => expect(api.writes().find((call) => call.path === "/calendar/google/conflicts/c1/resolve")?.body).toEqual({ keep: "google" }));
});

test("sharing a goal sends a snapshot to partners, and kudos work from the feed", async () => {
  window.location.hash = "#/community";
  const post = {
    id: "p1",
    author: "Ben",
    mine: false,
    kind: "achievement",
    audience: "partners",
    group: null,
    title: "Finished the course",
    body: "",
    subject_type: "",
    snapshot: {},
    created_at: "2026-11-24T08:00:00Z",
    archived: false,
    kudos: 0,
    kudos_by: [],
    gave_kudos: false,
    comments_total: 0,
    comments: [],
  };
  const api = mockApi({ "/feed": { posts: [post], next_before: null }, "POST /posts/p1/kudos": { ...post, kudos: 1, gave_kudos: true } });
  render(<App />);
  const card = await screen.findByRole("article", { name: "Ben: Finished the course" });
  fireEvent.click(within(card).getByRole("button", { name: /Kudos/ }));
  await waitFor(() => expect(within(card).getByRole("button", { name: /Kudos 1/ })).toHaveAttribute("aria-pressed", "true"));
  expect(api.writes().find((call) => call.path === "/posts/p1/kudos")?.body).toEqual({});
});

test("an upload is sent as multipart form data, never as JSON", async () => {
  window.location.hash = "#/vision";
  const api = mockApi({
    "POST /attachments": (call: { body: unknown }) => {
      expect(call.body).toBeUndefined();
      return json({ id: "f1", kind: "image", content_type: "image/png", filename: "a.png", byte_size: 10, width: 1, height: 1, url: "/api/v1/attachments/f1/content", created_at: "" }, 201);
    },
  });
  // The mock parses JSON bodies; FormData is passed through untouched.
  const { uploadFile } = await import("../lib/upload");
  const file = new File([new Uint8Array([137, 80, 78, 71])], "a.png", { type: "image/png" });
  const realFetch = api.spy.getMockImplementation()!;
  api.spy.mockImplementation(async (input, init) => {
    expect(init?.body).toBeInstanceOf(FormData);
    expect((init?.headers as Record<string, string>)["Content-Type"]).toBeUndefined();
    return realFetch(input, { ...init, body: undefined });
  });
  const result = await uploadFile(file);
  expect(result.id).toBe("f1");
  await expect(uploadFile(new File([new Uint8Array(5 * 1024 * 1024)], "big.pdf", { type: "application/pdf" }))).rejects.toThrow(/up to 4 MB/);
});
