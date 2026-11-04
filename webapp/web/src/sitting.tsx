/*
 * One sitting per browser tab, created when the page loads (plan 5.1: runs are
 * jobs with an id). Creating one is free: nothing runs and nothing is billed
 * until an agent is started, which these screens never do. Previews hang on it
 * (a bank version is put on the sitting, then prepared for STACK).
 *
 * The promise is kept at module level so React's development double-mount
 * doesn't make two sittings for one tab.
 */
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError } from "./api";

let thisTabsSitting: Promise<string> | null = null;

function sittingForThisTab(): Promise<string> {
  if (!thisTabsSitting) {
    thisTabsSitting = api.createSitting().then((s) => s.id);
    // A failed attempt is forgotten, so "Try again" makes a fresh one.
    thisTabsSitting.catch(() => { thisTabsSitting = null; });
  }
  return thisTabsSitting;
}

interface SittingState {
  id: string | null;
  error: ApiError | null;
}

const SittingContext = createContext<SittingState>({ id: null, error: null });

export function SittingProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SittingState>({ id: null, error: null });
  useEffect(() => {
    sittingForThisTab().then(
      (id) => setState({ id, error: null }),
      (error) => setState({ id: null, error: error instanceof ApiError ? error : new ApiError(0, String(error)) }),
    );
  }, []);
  return <SittingContext.Provider value={state}>{children}</SittingContext.Provider>;
}

export const useSitting = () => useContext(SittingContext);
