/*
 * A page opened starts at its top (Michele, 2026-11-25: a question opened after scrolling down a
 * list, or down another question, opened as far down as the last page was, below the start of its
 * preview, the same question opened again too).
 *
 * The router keeps the window where it was when the address changes, so this puts it back at the
 * top whenever a new page is opened (PUSH or REPLACE to another path). Back and Forward (POP) leave
 * it to the browser, which returns to where the person was on that page. A change of the query alone
 * (a filter, a tab inside the page) is the same page and keeps its place.
 */
import { useLayoutEffect, useRef } from "react";
import { useLocation, useNavigationType } from "react-router";

export function useScrollToTopOnNewPage(): void {
  const { pathname } = useLocation();
  const navigationType = useNavigationType();
  const last = useRef(pathname);
  useLayoutEffect(() => {
    if (pathname === last.current) return;
    last.current = pathname;
    if (navigationType !== "POP") window.scrollTo(0, 0);
  }, [pathname, navigationType]);
}
