import { useEffect, useState } from "react";
import { api, ApiError, type Prepared } from "../api";

/* The question on record `seq` of the sitting, prepared for the student preview. */
export function usePreparedRecord(sittingId: string, seq: number | null) {
  const [state, setState] = useState<{ prepared: Prepared | null; error: ApiError | null; key: string }>({ prepared: null, error: null, key: "" });
  const [round, setRound] = useState(0);
  const key = seq === null ? "" : `${sittingId}|${seq}|${round}`;
  useEffect(() => {
    if (seq === null) return;
    let live = true;
    api.prepare(sittingId, seq).then(
      (prepared) => live && setState({ prepared, error: null, key }),
      (error) => live && setState({ prepared: null, error: error instanceof ApiError ? error : new ApiError(0, String(error)), key }),
    );
    return () => { live = false; };
  }, [key, sittingId, seq]);
  const current = state.key === key;
  return { prepared: current ? state.prepared : null, error: current ? state.error : null, retry: () => setRound((r) => r + 1) };
}
