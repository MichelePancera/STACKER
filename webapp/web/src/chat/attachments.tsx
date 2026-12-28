/*
 * Images on a message (plan 3.6; decision 41, Michele 2026-10-12): the paperclip, paste
 * (Ctrl+V) and drop.
 *
 * Each image is read ONCE into text by the server (/api/transcribe, one billed call), as
 * soon as it is attached. The person sees that text and can correct it; only the text goes
 * with the message, so every agent stays text-only and any model can run them
 * (agents/attachments.py). The image itself stays in this browser.
 *
 * A Moodle XML file (.xml) goes with the message as it is (2026-12-28): the server holds it and
 * tells the assistant its name and the questions in it (agents/bring_in.py).
 *
 * A message can also point to the person's materials (From materials, the book beside the
 * paperclip; agents/materials.py): the assistant then reads that file itself.
 *
 * A document (PDF, Word, text) attached here goes into the person's materials, private to them, and the
 * message points to it (2026-12-28): it was refused with a line telling them to add it there first, and a
 * tester's exercise sheet twice never reached the assistant.
 *
 * Big photos are shrunk here first: the server takes PNG or JPEG up to 3.75 MB, and the
 * desktop app carries no image library to do it there. Drawing on a canvas also applies a
 * phone photo's rotation, which a model reading the raw file might not.
 */
import { useCallback, useEffect, useRef, useState, type ClipboardEvent, type DragEvent } from "react";
import { useLocation, useNavigate } from "react-router";
import { api, ApiError, type ImageText, type MaterialItem } from "../api";
import { Icon, MenuButton } from "../components/ui";
import { hrefFor } from "../shell/pages";

export type Attachment = {
  id: number;
  name: string;
  thumb: string;                      // an object URL for the chip's picture
  state: "reading" | "ready" | "failed";
  text: string;                       // the transcription, as the person leaves it
  problem?: string;                   // why it failed, in plain words
};

// The long side a photo is shrunk to, and the most the server takes (agents/attachments.py).
const LONG_SIDE = 2000;
const MAX_BYTES = 3_750_000;

/* The base64 of a Blob, without the data: prefix (also what the Materials page sends). */
export function base64Of(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).replace(/^data:[^,]*,/, ""));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

/* What is sent: a small PNG (a screenshot) as it is; anything else redrawn as a JPEG, shrunk to LONG_SIDE. */
async function prepared(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);   // applies a photo's rotation
  try {
    const longSide = Math.max(bitmap.width, bitmap.height);
    if (file.type === "image/png" && file.size <= MAX_BYTES && longSide <= LONG_SIDE) return base64Of(file);
    const scale = Math.min(1, LONG_SIDE / longSide);
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const context = canvas.getContext("2d");
    if (!context) throw new Error("no canvas");
    context.fillStyle = "#ffffff";                 // a transparent screenshot reads as black otherwise
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    for (const quality of [0.9, 0.75, 0.6]) {
      const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
      if (blob && blob.size <= MAX_BYTES) return base64Of(blob);
    }
    throw new Error("still too big");
  } finally {
    bitmap.close();
  }
}

/* The name the assistant sees: the file's own, or a numbered one for a pasted screenshot (the browser calls them all "image.png"). */
function nameFor(file: File, count: number): string {
  if (!file.name || file.name === "image.png") return `screenshot-${count}.png`;
  return file.name;
}

/* A question or an export from Moodle: its file name says so (browsers give .xml several types). */
export function isMoodleFile(file: { name: string }): boolean {
  return file.name.toLowerCase().endsWith(".xml");
}

/* A document the materials take (agents/materials.py's ALLOWED_SUFFIXES, images apart). */
const isDocument = (file: { name: string }) => /\.(pdf|docx|txt|md|tex)$/i.test(file.name);

/* The files on the message being written: add, read, correct, remove. `bank`: whose materials a document joins. */
export function useAttachments(initialMaterials: string[] = [], bank = "") {
  const [items, setItems] = useState<Attachment[]>([]);
  // The materials the message points to, by name ("shared/cap3.pdf").
  const [materials, setMaterials] = useState<string[]>(initialMaterials);
  const nextId = useRef(1);
  const itemsRef = useRef(items);
  useEffect(() => { itemsRef.current = items; }, [items]);

  const update = useCallback((id: number, change: Partial<Attachment>) => {
    setItems((all) => all.map((a) => (a.id === id ? { ...a, ...change } : a)));
  }, []);

  const add = useCallback((files: File[]) => {
    for (const file of files) {
      const id = nextId.current++;
      const name = nameFor(file, id);
      const isImage = file.type.startsWith("image/");
      if (isMoodleFile(file)) {
        setItems((all) => [...all, { id, name, thumb: "", text: "", state: "reading" }]);
        file.text().then((text) => update(id, { state: "ready", text }),
          () => update(id, { state: "failed", problem: "This file couldn't be read." }));
        continue;
      }
      if (isDocument(file) && bank) {
        setItems((all) => [...all, { id, name, thumb: "", text: "", state: "reading" }]);
        base64Of(file).then((data) => api.addMaterial(bank, name, data, "private", true)).then((added) => {
          setItems((all) => all.filter((a) => a.id !== id));
          setMaterials((all) => all.includes(added.name) ? all : [...all, added.name]);
        }, (e: unknown) => update(id, { state: "failed", problem: e instanceof ApiError ? e.detail : "This file couldn't be read." }));
        continue;
      }
      setItems((all) => [...all, {
        id, name, thumb: isImage ? URL.createObjectURL(file) : "", text: "",
        state: isImage ? "reading" : "failed",
        problem: isImage ? undefined : "Images, PDF, Word and text files, and Moodle XML files can be attached.",
      }]);
      if (!isImage) continue;
      prepared(file)
        .then((data) => api.transcribe(name, data))
        .then((read) => update(id, { state: "ready", text: read.text }),
          (e: unknown) => update(id, {
            state: "failed",
            problem: e instanceof ApiError ? e.detail : "This image couldn't be opened. Try a PNG or JPEG copy of it.",
          }));
    }
  }, [update, bank]);

  const remove = useCallback((id: number) => {
    setItems((all) => {
      const gone = all.find((a) => a.id === id);
      if (gone?.thumb) URL.revokeObjectURL(gone.thumb);
      return all.filter((a) => a.id !== id);
    });
  }, []);

  const clear = useCallback(() => {
    setItems((all) => { all.forEach((a) => a.thumb && URL.revokeObjectURL(a.thumb)); return []; });
    setMaterials([]);
  }, []);

  // Free the pictures when the box goes away.
  useEffect(() => () => itemsRef.current.forEach((a) => a.thumb && URL.revokeObjectURL(a.thumb)), []);

  const setText = useCallback((id: number, text: string) => update(id, { text }), [update]);
  const reading = items.some((a) => a.state === "reading");
  const images: ImageText[] = items.filter((a) => a.state === "ready" && a.text.trim()).map((a) => ({ name: a.name, text: a.text }));
  return { items, add, remove, clear, setText, reading, images, materials, setMaterials };
}

export type Attachments = ReturnType<typeof useAttachments>;

/* Paste and drop on a box: files the box takes; anything else (text) pastes as usual. */
export function pasteAndDrop(attachments: Attachments) {
  const filesOf = (list: FileList | null) => Array.from(list ?? []);
  return {
    onPaste: (e: ClipboardEvent) => {
      const files = filesOf(e.clipboardData.files).filter((f) => f.type.startsWith("image/") || isMoodleFile(f) || isDocument(f));
      if (!files.length) return;
      e.preventDefault();
      attachments.add(files);
    },
    onDragOver: (e: DragEvent) => { if (e.dataTransfer.types.includes("Files")) e.preventDefault(); },
    onDrop: (e: DragEvent) => {
      const files = filesOf(e.dataTransfer.files);
      if (!files.length) return;
      e.preventDefault();
      attachments.add(files);
    },
  };
}

/* The paperclip: opens the file picker. */
export function AttachButton({ attachments, disabled }: { attachments: Attachments; disabled?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const label = "Attach a photo of an exercise, a screenshot, a PDF or Word file, or a Moodle XML file. You can also paste or drop one here.";
  return (
    <>
      <input ref={input} type="file" className="sr-only" tabIndex={-1} aria-hidden="true" multiple accept="image/*,.xml,.pdf,.docx,.txt,.md,.tex"
        onChange={(e) => { attachments.add(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
      <button type="button" className="btn btn--quiet btn--sm btn--icon" aria-label={label} title={label} disabled={disabled}
        onClick={() => input.current?.click()}>
        <Icon name="clip" />
      </button>
    </>
  );
}

/* From materials: the book beside the paperclip, always there in a bank (the UI restructure,
   docs/ui_restructure.md 8.6: your materials are met here, on New question and in the Questions
   head); with none yet it says so, and the way to add one is in the menu either way. */
export function MaterialPicker({ bank, attachments }: { bank: string; attachments: Attachments }) {
  const navigate = useNavigate();
  const [list, setList] = useState<MaterialItem[] | null>(null);
  // Read again on every page change, not once: the chat panel stays alive from page to page
  // (issue #6), so a material added on the Materials page must show once the person moves on
  // (found 2026-10-13, when the panel started open: its list was read before any material existed).
  const { pathname } = useLocation();
  useEffect(() => {
    if (!bank) return;
    let live = true;
    api.materials(bank).then((r) => live && setList(r.materials), () => live && setList([]));
    return () => { live = false; };
  }, [bank, pathname]);
  const ready = (list ?? []).filter((m) => m.state === "ready");
  if (!bank) return null;
  const { materials, setMaterials } = attachments;
  const label = "Attach from your materials: the assistant reads the file with your next message.";
  return (
    <MenuButton id="materials" button={(open, toggle) => (
      <button type="button" className="btn btn--quiet btn--sm btn--icon" aria-label={label} title={label}
        aria-expanded={open} aria-haspopup="menu" onClick={toggle}><Icon name="book" /></button>
    )} items={[
      { label: "Your materials" },
      ...(list && !ready.length ? [{ note: "None yet: add your notes or a textbook's pages, and the assistants can read them." }] : []),
      ...ready.map((m) => ({
        text: m.filename, hint: m.scope === "shared" ? "everyone" : "only you", checked: materials.includes(m.name),
        onSelect: () => setMaterials(materials.includes(m.name) ? materials.filter((n) => n !== m.name) : [...materials, m.name]),
      })),
      "sep",
      { text: ready.length ? "Manage materials…" : "Add materials…", icon: "settings", onSelect: () => navigate(hrefFor("materials", { bank })) },
    ]} />
  );
}

/* The attached images and materials: a chip each, and the text each image gives the assistant, to check and correct. */
export function AttachmentList({ attachments }: { attachments: Attachments }) {
  if (!attachments.items.length && !attachments.materials.length) return null;
  return (
    <div className="attachments stack-s">
      <div className="row-s attachments__chips">
        {attachments.materials.map((name) => (
          <span key={name} className="chip chip--file" title="The assistant reads this file with your next message">
            <Icon name="book" /><span className="chip__text">{name.replace(/^(shared|private)\//, "")}</span>
            <button type="button" className="chip__x" aria-label={`Don't send ${name}`}
              onClick={() => attachments.setMaterials(attachments.materials.filter((n) => n !== name))}><Icon name="x" /></button>
          </span>
        ))}
        {attachments.items.map((a) => (
          <span key={a.id} className={["chip", "chip--file", a.state === "failed" && "chip--failed"].filter(Boolean).join(" ")}
            title={isMoodleFile(a) ? "The assistant can check it, put it right or add its questions to your bank" : a.state === "ready" ? `The text read from ${a.name} goes with your next message` : a.name}>
            {a.thumb ? <img className="chip__thumb" src={a.thumb} alt="" /> : <Icon name="file" />}
            <span className="chip__text">{a.name}</span>
            <span className="muted small" role={a.state === "reading" ? "status" : undefined}>
              {a.state === "reading" ? <><span className="pulse pulse--live" aria-hidden="true" /> Reading…</> : a.state === "ready" ? "Read" : "Not read"}
            </span>
            <button type="button" className="chip__x" aria-label={`Remove ${a.name}`} onClick={() => attachments.remove(a.id)}>
              <Icon name="x" />
            </button>
          </span>
        ))}
      </div>
      {attachments.items.map((a) => a.state === "failed" ? (
        <p key={a.id} className="field-error" role="alert"><Icon name="alert" /><span><b>{a.name}:</b> {a.problem}</span></p>
      ) : a.state === "ready" && !isMoodleFile(a) ? (
        <details key={a.id} className="thinking attachments__text">
          <summary>What the assistant reads from {a.name} (check it)</summary>
          <label className="sr-only" htmlFor={`image-text-${a.id}`}>The text read from {a.name}</label>
          <textarea id={`image-text-${a.id}`} className="textarea attachments__textarea" rows={6} value={a.text}
            onChange={(e) => attachments.setText(a.id, e.target.value)} />
          <p className="hint">Read by AI from the image. Correct anything misread: only this text goes to the assistant, not the image.</p>
        </details>
      ) : null)}
    </div>
  );
}
