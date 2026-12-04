/**
 * Where the session token lives: localStorage, so a student stays signed in on their phone (architecture §2: 30 days
 * for students, 8 hours for staff, refreshed on use). The token holds no personal data, only the person's id.
 */

import type { SessionResponse } from "../api/types";

const KEY = "kpp-session";

export type StoredSession = { token: string; expiresAt: string };

/** Local development against the real API: the seeded-people picker replaces Google. */
export const DEV_SIGN_IN = process.env.NEXT_PUBLIC_DEV_SIGN_IN === "true";

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    // Blocked site data or private mode: the session then lasts until the page reloads.
    return null;
  }
}

let memory: StoredSession | null = null;

function usable(value: unknown): value is StoredSession {
  if (!value || typeof value !== "object") return false;
  const { token, expiresAt } = value as Record<string, unknown>;
  return typeof token === "string" && token.length > 0 && typeof expiresAt === "string" && Date.parse(expiresAt) > Date.now();
}

/** The stored session, or null when there is none or it has expired (it is then removed). */
export function getSession(): StoredSession | null {
  const raw = storage()?.getItem(KEY);
  if (!raw) return usable(memory) ? memory : null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (usable(parsed)) return parsed;
  } catch {
    // Malformed: treat as signed out.
  }
  clearSession();
  return null;
}

/** Stores what any sign-in or refresh endpoint returned. */
export function saveSession(response: SessionResponse) {
  const next = { token: response?.token, expiresAt: response?.expires_at };
  if (!usable(next)) throw new Error("The server sent an invalid sign-in response. Please try again.");
  memory = next;
  storage()?.setItem(KEY, JSON.stringify(next));
}

export function clearSession() {
  memory = null;
  storage()?.removeItem(KEY);
}
