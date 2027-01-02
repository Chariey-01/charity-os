import { enqueueWrite, markConflict, pendingWrites, removeWrite } from "./offlineQueue";

export type Conflict = { id: string; title: string; start_at: string; end_at: string };

export class ApiError extends Error {
  status: number;
  code: string;
  fields: Record<string, string[] | string>;
  conflicts: Conflict[];

  constructor(message: string, status: number, code = "error", fields = {}, conflicts: Conflict[] = []) {
    super(message);
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.conflicts = conflicts;
  }

  get offline() {
    return this.status === 0;
  }

  get queued() {
    return this.code === "queued_offline";
  }
}

function cookie(name: string) {
  return document.cookie.split("; ").find((row) => row.startsWith(`${name}=`))?.split("=")[1] ?? "";
}

function firstMessage(payload: unknown): string | null {
  if (!payload || typeof payload !== "object") return null;
  const record = payload as Record<string, unknown>;
  if (typeof record.detail === "string") return record.detail;
  const error = record.error as { message?: string } | undefined;
  if (error?.message) return error.message;
  for (const value of Object.values(record)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
    if (typeof value === "string") return value;
  }
  return null;
}

let sessionEnded: (() => void) | null = null;

/**
 * Called when the server says the request is not signed in
 * (``error.code === "not_authenticated"``): the session expired, was signed
 * out elsewhere or was erased. CSRF and permission failures never call it.
 */
export function onSessionEnded(handler: (() => void) | null) {
  sessionEnded = handler;
}

const MUTATING = new Set(["POST", "PUT", "PATCH", "DELETE"]);

function methodOf(init?: RequestInit) {
  return (init?.method ?? "GET").toUpperCase();
}

function headerMap(headers: HeadersInit | undefined): Record<string, string> {
  if (!headers) return {};
  if (headers instanceof Headers) return Object.fromEntries(headers.entries());
  if (Array.isArray(headers)) return Object.fromEntries(headers);
  return { ...headers };
}

function canQueue(path: string, init: RequestInit & { json?: unknown }) {
  if (!MUTATING.has(methodOf(init))) return false;
  if (path.startsWith("/auth/")) return false;
  if (init.body instanceof FormData) return false;
  return true;
}

function queueFailedWrite(path: string, init: RequestInit & { json?: unknown }) {
  const headers = headerMap(init.headers);
  const method = methodOf(init);
  if (method === "POST" && !headers["Idempotency-Key"]) headers["Idempotency-Key"] = newId();
  const id = headers["Idempotency-Key"] || newId();
  enqueueWrite({ id, method, path, json: init.json, headers });
  throw new ApiError("Saved on this device. It will sync when you reconnect.", 0, "queued_offline");
}

type ApiInit = RequestInit & { json?: unknown; replay?: boolean };

/** Same-origin JSON client with session cookies and CSRF. */
export async function api<T>(path: string, init?: ApiInit, retried = false): Promise<T> {
  const { json, replay, ...rest } = init ?? {};
  const method = methodOf(rest);
  const headersIn = headerMap(rest.headers);
  // Creates always carry a key so a dropped response or an offline replay
  // cannot store a second row.
  if (method === "POST" && !path.startsWith("/auth/") && !headersIn["Idempotency-Key"] && !(rest.body instanceof FormData)) {
    headersIn["Idempotency-Key"] = newId();
  }
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      credentials: "same-origin",
      ...rest,
      method,
      body: json !== undefined ? JSON.stringify(json) : rest.body,
      headers: {
        // FormData sets its own multipart boundary.
        ...(rest.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        "X-CSRFToken": decodeURIComponent(cookie("csrftoken")),
        ...headersIn,
      },
    });
  } catch {
    if (!replay && canQueue(path, { ...rest, json, headers: headersIn })) {
      queueFailedWrite(path, { ...rest, json, headers: headersIn });
    }
    throw new ApiError("You appear to be offline. Changes need a connection.", 0, "offline");
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const error = payload?.error ?? {};
    // A rejected CSRF token is refused before the view runs, so nothing was
    // saved: fetch a fresh token and send the same request once more.
    if (error.code === "csrf_failed" && !retried && path !== "/auth/csrf") {
      await api("/auth/csrf").catch(() => undefined);
      return api<T>(path, init, true);
    }
    if (error.code === "not_authenticated" && !path.startsWith("/auth/")) sessionEnded?.();
    throw new ApiError(
      firstMessage(payload) ?? `Request failed (${response.status})`,
      response.status,
      error.code ?? (response.status === 409 ? "conflict" : "error"),
      error.fields ?? (payload && typeof payload === "object" && !payload.error ? payload : {}),
      error.conflicts ?? [],
    );
  }
  if (response.status === 204) return undefined as T;
  // DRF renders Response(None) as an empty body; treat it as JSON null.
  const text = await response.text();
  return (text ? JSON.parse(text) : null) as T;
}

/**
 * POST JSON. Pass `idempotencyKey` (one per user action, reused only when
 * retrying that same action) and the server replays its first answer
 * instead of creating a second record; see backend/api/idempotency.py.
 * A key is generated when the caller does not pass one.
 */
export function post<T>(path: string, json: unknown = {}, options: { idempotencyKey?: string } = {}) {
  const headers = { "Idempotency-Key": options.idempotencyKey ?? newId() };
  return api<T>(path, { method: "POST", json, headers });
}

export function patch<T>(path: string, json: unknown) {
  return api<T>(path, { method: "PATCH", json });
}

export function newId() {
  return crypto.randomUUID();
}

export type FlushResult = { synced: number; conflicts: number; remaining: number };

/** Replay queued writes in order. Stops when the network drops again. */
export async function flushOfflineQueue(): Promise<FlushResult> {
  let synced = 0;
  let conflicts = 0;
  for (const item of pendingWrites()) {
    if (item.conflict) {
      conflicts += 1;
      continue;
    }
    try {
      await api(item.path, { method: item.method, json: item.json, headers: item.headers, replay: true });
      removeWrite(item.id);
      synced += 1;
    } catch (err) {
      if (err instanceof ApiError && err.offline) break;
      if (err instanceof ApiError && (err.status === 409 || err.code === "version_conflict" || err.code === "idempotency_key_reused")) {
        markConflict(item.id, err.message);
        conflicts += 1;
        continue;
      }
      if (err instanceof ApiError && item.method === "DELETE" && err.status === 404) {
        removeWrite(item.id);
        synced += 1;
        continue;
      }
      if (err instanceof ApiError) {
        markConflict(item.id, err.message);
        conflicts += 1;
        continue;
      }
      break;
    }
  }
  return { synced, conflicts, remaining: pendingWrites().length };
}
