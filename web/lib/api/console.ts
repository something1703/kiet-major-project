/**
 * The developer console's own calls (Phase 5 step 3). The console token (one hour) is kept in memory only: a reload
 * means opening the console again, so it never sits in storage.
 */

import { ApiError } from "./client";
import { getSession } from "../auth/session";

const BASE = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
let consoleToken: string | null = null;

async function call<T>(method: string, path: string, body?: unknown, token?: string | null): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json", "Content-Type": "application/json" };
  const bearer = token ?? consoleToken;
  if (bearer) headers.Authorization = `Bearer ${bearer}`;
  let response: Response;
  try {
    response = await fetch(`${BASE}/api/console${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "Couldn't reach the server.");
  }
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const { detail, code } = (data ?? {}) as { detail?: unknown; code?: unknown };
    throw new ApiError(response.status, typeof detail === "string" ? detail : "The request failed.", typeof code === "string" ? code : null);
  }
  return data as T;
}

export type QueryResult = { columns: string[]; rows: unknown[][]; truncated: boolean; ms: number };
export type FixResult = { columns: string[]; rows: unknown[][]; count: number; committed: boolean; token: string };

export const consoleApi = {
  open: async () => {
    const opened = await call<{ token: string; expires_at: string }>("POST", "/session", undefined, getSession()?.token ?? null);
    consoleToken = opened.token;
    return opened;
  },
  isOpen: () => consoleToken !== null,
  query: (sql: string) => call<QueryResult>("POST", "/query", { sql }),
  preview: (sql: string, reason: string) => call<FixResult>("POST", "/fix/preview", { sql, reason }),
  commit: (sql: string, reason: string, count: number, token: string) => call<FixResult>("POST", "/fix/commit", { sql, reason, count, token }),
  jobs: () => call<{ counts: Record<string, number>; failed: { id: number; kind: string; attempts: number; error: string | null; updated_at: string }[] }>("GET", "/jobs"),
  jobAction: (id: number, action: "retry" | "give_up", reason: string) => call<unknown>("POST", `/jobs/${id}`, { action, reason }),
  health: () => call<{ tables: { table: string; rows: number; bytes: number }[] }>("GET", "/health"),
  verifyLog: () => call<{ ok: boolean; entries: number; last_id: number | null; problem: string | null }>("POST", "/verify-log"),
};
