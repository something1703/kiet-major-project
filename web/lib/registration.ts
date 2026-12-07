/**
 * A student without an account (docs/plan/07): after Google proves their KIET email, the API gives a short registration
 * token (two hours), kept for this tab only. It is not a session: it opens the registration form and nothing else.
 */

import type { RegistrationStart } from "./api/types";

const KEY = "kpp-registration";

export type RegistrationToken = { token: string; expiresAt: string };

function store(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function saveRegistrationToken(start: RegistrationStart) {
  store()?.setItem(KEY, JSON.stringify({ token: start.token, expiresAt: start.expires_at }));
}

export function getRegistrationToken(): RegistrationToken | null {
  try {
    const value = JSON.parse(store()?.getItem(KEY) ?? "null") as RegistrationToken | null;
    return value && Date.parse(value.expiresAt) > Date.now() ? value : null;
  } catch {
    return null;
  }
}

export function clearRegistrationToken() {
  store()?.removeItem(KEY);
}
