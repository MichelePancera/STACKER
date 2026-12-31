/* Whether the page on screen has the Guide's own box (components/AskBox.tsx): the chat's rail beside it would be a second way to the same chat. */
import { useEffect, useSyncExternalStore } from "react";

let boxes = 0;
const heard = new Set<() => void>();
const add = (n: number) => { boxes += n; heard.forEach((tell) => tell()); };

export function useAskBoxShown(): boolean {
  return useSyncExternalStore((tell) => { heard.add(tell); return () => { heard.delete(tell); }; }, () => boxes > 0);
}
export function useThisIsTheAskBox(): void {
  useEffect(() => { add(1); return () => add(-1); }, []);
}
