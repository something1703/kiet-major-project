/**
 * The one way the web app calls the API. Deployed, the API is on the same hostname under /api (no CORS); in
 * development NEXT_PUBLIC_API_URL points at the API container (http://localhost:8000).
 */

import { clearSession, getSession } from "../auth/session";
import type { DevPerson, Me, PersonDetail, SessionResponse } from "./types";

const BASE = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");

/** A refusal or failure, with the server's sentence (`detail`) and, for some, a code the UI turns into a screen. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly code: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Something went wrong. Please check your connection and try again.";
}

type SessionEndedHandler = (error: ApiError) => void;
let onSessionEnded: SessionEndedHandler | null = null;

/** The auth provider listens here: any 401 means the session has ended. */
export function setSessionEndedHandler(handler: SessionEndedHandler | null) {
  onSessionEnded = handler;
}

async function request<T>(method: string, path: string, body?: unknown, { auth = true } = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const session = auth ? getSession() : null;
  if (session) headers.Authorization = `Bearer ${session.token}`;
  let response: Response;
  try {
    response = await fetch(`${BASE}/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "Couldn't reach the server. Please check your connection and try again.");
  }
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const { detail, code } = (data ?? {}) as { detail?: unknown; code?: unknown };
    const error = new ApiError(
      response.status,
      typeof detail === "string" ? detail : "Something went wrong. Please try again.",
      typeof code === "string" ? code : null,
    );
    if (response.status === 401 && auth && session) {
      clearSession();
      onSessionEnded?.(error);
    }
    throw error;
  }
  return data as T;
}

export const api = {
  googleSignIn: (credential: string) => request<SessionResponse>("POST", "/auth/google", { credential }, { auth: false }),
  devPeople: () => request<DevPerson[]>("GET", "/dev/people", undefined, { auth: false }),
  devSignIn: (email: string) => request<SessionResponse>("POST", "/dev/sign-in", { email }, { auth: false }),
  refresh: () => request<SessionResponse>("POST", "/auth/refresh"),
  logout: () => request<void>("POST", "/auth/logout"),
  me: () => request<Me>("GET", "/me"),
  acceptConsent: (version: string) => request<void>("POST", "/me/consent", { version }),
  person: (id: string) => request<PersonDetail>("GET", `/people/${encodeURIComponent(id)}`),
};
