/**
 * Outbox for JSON writes made while the network is down.
 *
 * The server remains the system of record. This queue only holds requests
 * that never reached Django, so a reconnect can replay them. Creates carry
 * an Idempotency-Key so a replay cannot store a second row. The queue is
 * kept in localStorage so a browser restart does not drop unsynced writes.
 */

export type QueuedWrite = {
  id: string;
  method: string;
  path: string;
  json?: unknown;
  headers: Record<string, string>;
  queuedAt: number;
  conflict?: string;
};

const KEY = "charityos:offline-writes";

function read(): QueuedWrite[] {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as QueuedWrite[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function write(items: QueuedWrite[]) {
  localStorage.setItem(KEY, JSON.stringify(items));
}

export function pendingWrites(): QueuedWrite[] {
  return read();
}

export function pendingCount() {
  return read().length;
}

export function enqueueWrite(item: Omit<QueuedWrite, "queuedAt">) {
  const items = read();
  if (items.some((existing) => existing.id === item.id)) return;
  items.push({ ...item, queuedAt: Date.now() });
  write(items);
}

export function removeWrite(id: string) {
  write(read().filter((item) => item.id !== id));
}

export function markConflict(id: string, message: string) {
  write(read().map((item) => (item.id === id ? { ...item, conflict: message } : item)));
}

export function clearQueue() {
  localStorage.removeItem(KEY);
}
