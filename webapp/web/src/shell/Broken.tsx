/*
 * When a piece of the app breaks: what the person sees instead of the router's own "Hey developer" screen, which
 * replaced the whole window, chat and top bar included (2026-12-29, found by watching the live work panel).
 *
 * BrokenPage takes the place of the page alone: the top bar, the chat and a run under way stay. BrokenApp is for the frame
 * itself. Guarded keeps an extra (the live work panel) from ever taking its page down: it goes, the page stays.
 * ReportLink is a new issue on the project's GitHub, filled in: the person reads it and sends it, or doesn't.
 */
import { Component, useEffect, useState, type ReactNode } from "react";
import { useLocation, useRouteError } from "react-router";
import { api } from "../api";
import { Button, ErrorCard } from "../components/ui";
import { pageAt } from "./pages";

export function ReportLink({ about, details = "", children }: { about: string; details?: string; children: ReactNode }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let gone = false;
    api.blankReport(about, details).then((r) => { if (!gone) setUrl(r.url); }, () => undefined);   // no server, no link
    return () => { gone = true; };
  }, [about, details]);
  return url ? <a className="btn" href={url} target="_blank" rel="noreferrer"
    title="Opens GitHub in your browser with the report filled in: read it, add what you were doing, and send it">{children} ↗</a> : null;
}

const saidBy = (error: unknown) => (error instanceof Error ? `${error.message}\n${(error.stack ?? "").split("\n").slice(0, 12).join("\n")}` : String(error));

export function BrokenPage() {
  const error = useRouteError();
  const { pathname, search } = useLocation();
  const name = pageAt(pathname, search)?.page.id ?? "";
  const details = saidBy(error);
  return (
    <div className="page">
      <ErrorCard title="This page stopped working." safe="It's a fault of the app, not something you did. What was saved is still there, and an assistant at work carries on."
        actions={<><Button kind="primary" onClick={() => window.location.reload()}>Open the page again</Button><Button to="/">Go to your questions</Button>
          <ReportLink about={`The ${name.replace(/_/g, " ") || "app's"} page stopped working`} details={details}>Report it</ReportLink></>}
        details={details} />
    </div>
  );
}

export function BrokenApp() {
  const details = saidBy(useRouteError());
  return (
    <div className="page">
      <ErrorCard title="The app stopped working in this window." safe="What was saved is still there, and an assistant at work carries on."
        actions={<><Button kind="primary" onClick={() => window.location.reload()}>Open it again</Button>
          <ReportLink about="The app's window stopped working" details={details}>Report it</ReportLink></>}
        details={details} />
    </div>
  );
}

export class Guarded extends Component<{ children: ReactNode }, { broken: boolean }> {
  state = { broken: false };
  static getDerivedStateFromError() { return { broken: true }; }
  componentDidCatch(error: unknown) { console.error("a piece of the page broke and was left out:", error); }
  render() { return this.state.broken ? null : this.props.children; }
}
