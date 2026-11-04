/* The question a held move asks (shell/leaveGuard.ts), on a page whose edits are kept only by saving them. */
import { Button, Dialog } from "../components/ui";
import type { LeaveGuard } from "./leaveGuard";

export function LeaveDialog({ guard, changes, text }: { guard: LeaveGuard; changes?: number; text?: string }) {
  if (!guard.asking) return null;
  const title = changes === undefined ? "You have unsaved changes"
    : changes === 1 ? "You have 1 unsaved change" : `You have ${changes} unsaved changes`;
  return (
    <Dialog title={title} onClose={guard.stay}
      foot={<>
        <Button kind="quiet" onClick={guard.leave}>Throw them away</Button>
        <Button kind="primary" onClick={guard.stay}>Keep editing</Button>
      </>}>
      <p>{text ?? "They're only on this page until you save them."}</p>
    </Dialog>
  );
}
