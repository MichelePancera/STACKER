/*
 * Questions as a sheet of paper: a button, and a dialog with the sheet as it will be printed
 * (webapp/server/sheet_routes.py draws it, STACK rendering each question). Printing is the
 * browser's own, whose window also saves a PDF. For ticked questions, a quiz, one question, and
 * what the Guide prepares in the chat.
 */
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ApiError } from "../api";
import { verbLabel } from "../components/nextActions";
import { Button, Dialog, ErrorCard } from "../components/ui";
import { preferredPreviewLanguage } from "../preview/previewMemory";

export type SheetTarget = { bank: string; title?: string; branch?: string; language?: string; answers?: boolean } & ({ paths: string[] } | { quiz: string });

function addressOf(target: SheetTarget, variant: number): string {
  const q = new URLSearchParams();
  if ("quiz" in target) q.set("quiz", target.quiz); else target.paths.forEach((p) => q.append("q", p));
  if (target.branch) q.set("branch", target.branch);
  if (target.title) q.set("title", target.title);
  if (target.language) q.set("sheet_language", target.language);
  const language = target.language || preferredPreviewLanguage();
  if (language) q.set("language", language);
  q.set("variant", String(variant));
  return `/api/banks/${encodeURIComponent(target.bank)}/sheet?${q}`;
}

export function PrintSheet({ target, kind = "secondary", size }: { target: SheetTarget; kind?: "primary" | "secondary" | "quiet"; size?: "sm" }) {
  // Drawn over the whole page, not inside the chat's own layer, where the top bar covered its head.
  const [over, setOver] = useState<HTMLElement | null>(null);
  const place = useRef<HTMLSpanElement>(null);
  return (
    <span ref={place}>
      <Button kind={kind} size={size} icon="print" onClick={() => setOver(place.current?.ownerDocument.body ?? document.body)}>{verbLabel("print_sheet")}</Button>
      {over ? createPortal(<SheetDialog target={target} onClose={() => setOver(null)} />, over) : null}
    </span>
  );
}

function SheetDialog({ target, onClose }: { target: SheetTarget; onClose: () => void }) {
  const [variant, setVariant] = useState(1);
  const [answers, setAnswers] = useState(!!target.answers);
  const [sheet, setSheet] = useState<{ address: string; failure?: string } | null>(null);
  const [drawn, setDrawn] = useState("");
  // The title as the person rewrote it on the sheet, kept when the numbers change.
  const title = useRef("");
  const frame = useRef<HTMLIFrameElement>(null);
  const address = addressOf(target, variant);
  // Asked for once here first, so a failure is words in this dialog and not a page of JSON in the frame;
  // the frame's own request is then answered from the server's memory.
  useEffect(() => {
    let live = true;
    fetch(address).then(async (r) => {
      if (!live) return;
      if (r.ok) setSheet({ address });
      else setSheet({ address, failure: String(((await r.json().catch(() => null)) as { detail?: unknown } | null)?.detail ?? new ApiError(r.status, "").message) });
    }, () => live && setSheet({ address, failure: "The app isn't answering." }));
    return () => { live = false; };
  }, [address]);
  useEffect(() => {
    const window = frame.current?.ownerDocument.defaultView ?? globalThis.window;
    const heard = (e: MessageEvent) => {
      const said = e.data as { type?: string; text?: string } | null;
      if (e.source !== frame.current?.contentWindow || !said) return;
      if (said.type === "sheet-ready") setDrawn(address);
      if (said.type === "title") title.current = String(said.text ?? "");
    };
    window.addEventListener("message", heard);
    return () => window.removeEventListener("message", heard);
  }, [address, sheet]);
  const tell = (message: object) => frame.current?.contentWindow?.postMessage(message, "*");
  const ready = drawn === address && sheet?.address === address && !sheet.failure;
  useEffect(() => { if (ready) tell({ type: "answers", show: answers }); }, [ready, answers]);
  useEffect(() => { if (ready && title.current) tell({ type: "title", text: title.current }); }, [ready]);
  return (
    <Dialog title="On paper" wide onClose={onClose} foot={<>
      <label className="check"><input type="checkbox" checked={answers} onChange={(e) => setAnswers(e.target.checked)} /><span>With the answers, on a page of their own</span></label>
      <span className="grow" />
      <Button onClick={() => setVariant((v) => v + 1)} disabled={!ready}>Other numbers</Button>
      <Button kind="primary" icon="print" onClick={() => tell({ type: "print" })} disabled={!ready}>Print or save as PDF</Button>
    </>}>
      {sheet?.failure && sheet.address === address
        ? <ErrorCard title="We couldn't make the sheet." safe={sheet.failure} />
        : <div className="sheet-frame">
            {ready ? null : <p className="muted" role="status">Drawing the questions…</p>}
            {sheet?.address === address ? <iframe key={address} ref={frame} title="The sheet" src={address} sandbox="allow-scripts allow-modals" /> : null}
          </div>}
    </Dialog>
  );
}
