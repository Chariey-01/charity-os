import { afterEach, describe, expect, it, vi } from "vitest";

import { api, flushOfflineQueue, post } from "./api";
import { clearQueue, pendingCount, pendingWrites } from "./offlineQueue";

describe("offline write queue", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    clearQueue();
  });

  it("queues a JSON write when the network drops and does not invent a server record", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }));

    await expect(post("/tasks", { title: "Offline task" }, { idempotencyKey: "offline-1" })).rejects.toMatchObject({
      code: "queued_offline",
    });
    expect(pendingCount()).toBe(1);
    expect(pendingWrites()[0]).toMatchObject({
      method: "POST",
      path: "/tasks",
      json: { title: "Offline task" },
    });
    expect(pendingWrites()[0].headers["Idempotency-Key"]).toBe("offline-1");
  });

  it("does not queue reads or sign-in", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }));
    await expect(api("/tasks")).rejects.toMatchObject({ code: "offline" });
    await expect(post("/auth/login", { email: "a", password: "b" })).rejects.toMatchObject({ code: "offline" });
    expect(pendingCount()).toBe(0);
  });

  it("replays queued writes with the same idempotency key and then clears them", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(new Response('{"id":"t1","title":"Offline task"}', { status: 201 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(post("/tasks", { title: "Offline task" }, { idempotencyKey: "offline-2" })).rejects.toMatchObject({
      code: "queued_offline",
    });
    const result = await flushOfflineQueue();
    expect(result).toEqual({ synced: 1, conflicts: 0, remaining: 0 });
    const replay = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(replay[0]).toBe("/api/v1/tasks");
    expect((replay[1].headers as Record<string, string>)["Idempotency-Key"]).toBe("offline-2");
    expect(pendingCount()).toBe(0);
  });

  it("keeps a conflicted write instead of dropping or duplicating it", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "stale", error: { code: "version_conflict", message: "stale" } }), { status: 409 }),
      );
    vi.stubGlobal("fetch", fetchMock);

    await expect(api("/tasks/t1", { method: "PATCH", json: { title: "Mine" } })).rejects.toMatchObject({
      code: "queued_offline",
    });
    const result = await flushOfflineQueue();
    expect(result.conflicts).toBe(1);
    expect(result.remaining).toBe(1);
    expect(pendingWrites()[0].conflict).toMatch(/stale/);
  });
});
