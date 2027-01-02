/**
 * Simulated second client and browser restart.
 *
 * The in-memory server is the system of record. Two independent fetch
 * clients share it the way two browsers share Django. A restart remounts
 * the app with the same session cookie behaviour: /me is asked again and
 * the task list is loaded from the server, not from localStorage.
 */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { api, post } from "../lib/api";
import { areas, day, json, prefs, user } from "../test/mockApi";
import { App } from "./App";

type TaskRow = {
  id: string;
  title: string;
  status: string;
  description: string;
  area: null;
  roadmap_item: null;
  priority: number;
  due_date: null;
  estimated_minutes: null;
  completed_at: null;
  archived_at: null;
  created_at: string;
  is_deep_work_default: boolean;
};

function memoryServer() {
  const tasks: TaskRow[] = [];
  let signedIn = false;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const path = url.replace("/api/v1", "").split("?")[0];
    const method = (init?.method ?? "GET").toUpperCase();
    if (path === "/auth/csrf") return json({ csrf_token: "t" });
    if (path === "/auth/login" && method === "POST") {
      signedIn = true;
      return json(user);
    }
    if (!signedIn && path !== "/auth/csrf") {
      return json({ detail: "Authentication credentials were not provided.", error: { code: "not_authenticated", message: "x" } }, 403);
    }
    if (path === "/me") return json(user);
    if (path === "/preferences") return json(prefs);
    if (path === "/areas") return json(areas);
    if (path === "/sessions/active") return new Response("", { status: 200 });
    if (path === "/schedule/day") return json(day());
    if (path === "/tasks" && method === "GET") {
      const search = url.includes("?") ? url.slice(url.indexOf("?")) : "";
      if (search.includes("status=done") || search.includes("archived=only")) return json([]);
      return json(tasks);
    }
    if (path === "/tasks" && method === "POST") {
      const body = JSON.parse(String(init?.body ?? "{}")) as { title: string };
      const row: TaskRow = {
        id: `t${tasks.length + 1}`,
        title: body.title,
        status: "todo",
        description: "",
        area: null,
        roadmap_item: null,
        priority: 0,
        due_date: null,
        estimated_minutes: null,
        completed_at: null,
        archived_at: null,
        created_at: "2026-11-24T10:00:00Z",
        is_deep_work_default: false,
      };
      tasks.push(row);
      return json(row, 201);
    }
    if (method === "GET") return json([]);
    return json({});
  });
  return { tasks, fetchMock, signIn: () => { signedIn = true; } };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

test("a second client sees a task written by the first, and a restart reloads it from the server", async () => {
  const server = memoryServer();
  vi.stubGlobal("fetch", server.fetchMock);

  // Device A signs in and writes a task. Nothing is stored in localStorage.
  await api("/auth/csrf");
  await post("/auth/login", { email: user.email, password: "secret" });
  const created = await post<TaskRow>("/tasks", { title: "From the laptop" }, { idempotencyKey: "device-a" });
  expect(created.title).toBe("From the laptop");
  expect(localStorage.getItem("charityos:tasks")).toBeNull();
  expect(server.tasks).toHaveLength(1);

  // Device B is a second client against the same server.
  const listed = await api<TaskRow[]>("/tasks");
  expect(listed.map((row) => row.title)).toContain("From the laptop");

  // Browser restart: remount the PWA. Session recovery asks /me, then loads tasks.
  server.signIn();
  window.location.hash = "#/tasks";
  render(<App />);
  expect(await screen.findByText("From the laptop")).toBeInTheDocument();
  const meCalls = server.fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/me"));
  expect(meCalls.length).toBeGreaterThan(0);
});

test("after a restart the app asks the server who is signed in instead of trusting local storage", async () => {
  localStorage.setItem("charityos:user", JSON.stringify(user));
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    json({ detail: "Authentication credentials were not provided.", error: { code: "not_authenticated", message: "x" } }, 403),
  );
  render(<App />);
  expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
});
