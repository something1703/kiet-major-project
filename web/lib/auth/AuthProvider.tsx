"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError, errorMessage, setSessionEndedHandler } from "../api/client";
import type { Me } from "../api/types";
import { forgetGoogleAccount } from "./google";
import { clearSession, getSession, saveSession } from "./session";

/** Sign-in refusals that get their own screen (server app/auth.py). */
export type RefusalCode = "not_on_list" | "not_kiet" | "inactive";

export type AuthState =
  | { status: "loading" }
  /** `expired`: the server ended the session; `signed_out`: the person chose to. */
  | { status: "signed_out"; reason?: "expired" | "signed_out" }
  | { status: "refused"; code: RefusalCode; message: string }
  | { status: "error"; message: string }
  | { status: "signed_in"; me: Me };

type AuthContextValue = {
  state: AuthState;
  signInWithGoogle: (credential: string) => Promise<void>;
  signInForDevelopment: (email: string) => Promise<void>;
  signOut: () => void;
  /** Loads the profile again (after consent, or to retry after an error). */
  reload: () => void;
  acceptConsent: (version: string) => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);
const REFUSALS: readonly string[] = ["not_on_list", "not_kiet", "inactive"];

async function load(): Promise<AuthState> {
  if (!getSession()) return { status: "signed_out" };
  try {
    const me = await api.me();
    // "Refreshed on use": a new token on every visit, so an active student never meets the expiry.
    api.refresh().then(saveSession).catch(() => undefined);
    return { status: "signed_in", me };
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return { status: "signed_out", reason: "expired" };
    return { status: "error", message: errorMessage(error) };
  }
}

function refusalOrError(error: unknown): AuthState {
  if (error instanceof ApiError && error.code && REFUSALS.includes(error.code)) {
    return { status: "refused", code: error.code as RefusalCode, message: error.message };
  }
  return { status: "error", message: errorMessage(error) };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    load().then((next) => {
      if (!cancelled) setState(next);
    });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  useEffect(() => {
    setSessionEndedHandler(() => setState({ status: "signed_out", reason: "expired" }));
    return () => setSessionEndedHandler(null);
  }, []);

  const reload = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  const finishSignIn = useCallback(
    async (exchange: Promise<Parameters<typeof saveSession>[0]>) => {
      setState({ status: "loading" });
      try {
        saveSession(await exchange);
        reload();
      } catch (error) {
        clearSession();
        setState(refusalOrError(error));
      }
    },
    [reload],
  );

  const signInWithGoogle = useCallback((credential: string) => finishSignIn(api.googleSignIn(credential)), [finishSignIn]);
  const signInForDevelopment = useCallback((email: string) => finishSignIn(api.devSignIn(email)), [finishSignIn]);

  const signOut = useCallback(() => {
    // Recorded on the server when it can be; the browser forgets the session either way.
    api.logout().catch(() => undefined).finally(clearSession);
    forgetGoogleAccount();
    setState({ status: "signed_out", reason: "signed_out" });
  }, []);

  const acceptConsent = useCallback(
    async (version: string) => {
      await api.acceptConsent(version);
      reload();
    },
    [reload],
  );

  const value = useMemo(
    () => ({ state, signInWithGoogle, signInForDevelopment, signOut, reload, acceptConsent }),
    [state, signInWithGoogle, signInForDevelopment, signOut, reload, acceptConsent],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>.");
  return context;
}

/** The signed-in person's profile. Only inside <SignedIn>, which renders after sign-in and consent. */
export function useMe(): Me {
  const { state } = useAuth();
  if (state.status !== "signed_in") throw new Error("useMe used before sign-in completed.");
  return state.me;
}
