/*
 * Improve: on a question, its draft, or the ticked ones (agents/improve.py; Michele, 2026-12-29). It opens the page
 * where what could be better is listed, already ticked (pages/AnalysisPage.tsx). Nothing changes before the person says so there.
 */
import { useState } from "react";
import { useNavigate } from "react-router";
import { analysisApi, ApiError } from "../api";
import { useAiReady } from "../chat/aiParts";
import { verbLabel } from "../components/nextActions";
import { Button, useToast } from "../components/ui";
import { inCents, useModels } from "../settings/models";
import { hrefFor } from "../shell/pages";

export function ImproveButton({ bank, paths, kind = "secondary", size, before, wait }: { bank: string; paths: string[]; kind?: "primary" | "secondary" | "quiet"; size?: "sm";
  /* What must happen first (the editor saves its draft), then it goes on. */
  before?: (then: () => void) => void;
  /* Why it can't start now, in words. */
  wait?: string }) {
  const navigate = useNavigate();
  const toast = useToast();
  const aiReady = useAiReady();
  const [busy, setBusy] = useState(false);
  const usual = useModels()?.typical.improve_look?.usd;
  const price = usual === undefined ? "" : ` Looking costs ${usual * paths.length < 0.005 ? "" : "about "}${inCents(usual * paths.length)}; the changes are another price, said before you ask for them.`;
  const start = async () => {
    setBusy(true);
    try {
      const { run } = await analysisApi.improve(bank, paths);
      navigate(hrefFor("analysis", { bank, run }));
    } catch (e) { toast(e instanceof ApiError ? e.detail : String(e), false); setBusy(false); }
  };
  return (
    <Button kind={kind} size={size} icon="better" loading={busy} loadingLabel="Starting…" disabled={aiReady === false || !!wait} onClick={() => { if (before) before(() => { void start(); }); else void start(); }}
      title={wait ? wait : aiReady === false ? "It needs an AI key: Settings, AI keys"
        : `Looks for what could be better in ${paths.length === 1 ? "it" : "them"}: answers marked wrongly, missing feedback, unclear words, a missing plan. You choose what is changed.${price}`}>
      {verbLabel("improve")}</Button>
  );
}
