/*
 * The question-wide settings (the SETTINGS section, agents/question_settings.py): matrix brackets,
 * multiplication sign, the standard feedback, the name (issue #85). The section holds one "KEY: value"
 * line for each setting changed or not at STACK's default; the file's own value shows for the others.
 */
import type { Box, EditAction } from "./editState";
import { Choice, CommitInput, CommitTextarea, Field } from "./fields";
import type { QuestionSettings } from "../api";

export interface SettingsEdit { get: (key: string) => string | undefined; set: (key: string, value: string) => void }

export function settingsEdit(box: Box | undefined, dispatch: (a: EditAction) => void): SettingsEdit {
  const lines = (box?.body ?? "").split("\n").filter((l) => l.trim());
  const at = (key: string) => lines.findIndex((l) => l.toUpperCase().startsWith(`${key.toUpperCase()}:`));
  return {
    get: (key) => { const i = at(key); return i < 0 ? undefined : lines[i].slice(key.length + 1).trim(); },
    set: (key, value) => {
      const line = `${key.toUpperCase()}: ${value.replace(/\s*\n\s*/g, " ").trim()}`;
      const i = at(key);
      const body = (i < 0 ? [...lines, line] : lines.map((l, k) => (k === i ? line : l))).join("\n");
      dispatch(box ? { type: "change", label: "SETTINGS", body } : { type: "add", sections: [{ label: "SETTINGS", body }] });
    },
  };
}

export function OptionsForm({ settings, edit }: { settings: QuestionSettings; edit: SettingsEdit }) {
  return (
    <div className="stack">
      <div className="grid-form">
        {settings.options.map((o) => (
          <Field key={o.key} label={o.label}>
            {(id, d) => <Choice id={id} describedBy={d} value={edit.get(o.key) ?? o.value ?? o.default}
              options={o.choices} onChange={(v) => edit.set(o.key, v)} />}
          </Field>
        ))}
      </div>
      {settings.standard_feedback.map((o) => (
        <Field key={o.key} label={o.label} hint={o.value === null && edit.get(o.key) === undefined
          ? "STACK's own words now. Type yours to replace them."
          : "HTML, shown to students above each tree's feedback. Empty: nothing is shown."}>
          {(id, d) => <CommitTextarea id={id} describedBy={d} rows={2} value={edit.get(o.key) ?? o.value ?? ""}
            onCommit={(v) => edit.set(o.key, v)} />}
        </Field>
      ))}
    </div>
  );
}

/* One of the question's own values shown in General: its name, its default mark. */
export function SettingField({ label, name, value, edit, hint }: { label: string; name: string; value: string; edit: SettingsEdit; hint?: string }) {
  return (
    <Field label={label} hint={hint}>
      {(id, d) => <CommitInput id={id} describedBy={d} value={edit.get(name) ?? value}
        onCommit={(v) => { if (v.trim()) edit.set(name, v); }} />}
    </Field>
  );
}
