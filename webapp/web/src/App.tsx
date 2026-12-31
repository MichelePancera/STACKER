/*
 * The web app's pages and their addresses (plan 3.1: every view has its own address).
 *
 * The addresses, names and places are in the page list (shell/pages.json, read by
 * shell/pages.ts), written once: here each page's id gets its view (VIEWS), and the routes
 * are built from the list, one per address. Instructions and Reference pages share /agents
 * (the view reads ?agent=). In a development build the app stops at load when a page of
 * the list has no view here, so a new page can't be listed without one.
 *
 * The router is a data router (createBrowserRouter), so a page with unsaved edits can hold any
 * move away until the person answers (shell/leaveGuard.tsx; the walk round of 2026-10-30: the
 * top bar left the editor without asking). The shell and its providers are the one layout
 * route every page sits in.
 *
 * Two addresses lead elsewhere (replacing the history entry, so Back skips them):
 *   /                    -> the last bank you opened (the first run, until done: Setup)
 *   /settings/assistants -> /pipeline (an assistant's on/off, model and effort are set there)
 */
import { tellWhenHere } from "./shell/here";
import { useEffect, type ReactElement } from "react";
import { createBrowserRouter, Navigate, Outlet, RouterProvider, useSearchParams, type RouteObject } from "react-router";
import { Button, EmptyState, ErrorCard, ToastProvider } from "./components/ui";
import { ChatProvider } from "./chat/ChatProvider";
import { useScreen } from "./chat/useChat";
import { AgentsPage } from "./pages/AgentsPage";
import { PipelinePage } from "./pages/PipelinePage";
import { BatchPage } from "./pages/BatchPage";
import { BankPage } from "./pages/BankPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ConversationPage } from "./pages/ConversationPage";
import { AnalysisPage } from "./pages/AnalysisPage";
import { DocumentPage } from "./pages/DocumentPage";
import { SetPage } from "./pages/SetPage";
import { MaterialsPage } from "./pages/MaterialsPage";
import { QuizPage, QuizzesPage } from "./pages/QuizzesPage";
import { QuizEditorPage } from "./pages/QuizEditor";
import { DraftsPage } from "./pages/DraftsPage";
import { RulesPage } from "./pages/RulesPage";
import { RequestPage } from "./pages/RequestPage";
import { RequestsPage } from "./pages/RequestsPage";
import { NewQuestionPage } from "./pages/NewQuestionPage";
import { DesignPage } from "./pages/DesignPage";
import { EditorPage } from "./pages/EditorPage";
import { PlanPage } from "./pages/PlanPage";
import { QuestionPage } from "./pages/QuestionPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SetupPage } from "./pages/SetupPage";
import { WritingPage } from "./pages/WritingPage";
import { useDesktopSettings } from "./settings/parts";
import { useBanks } from "./bankData";
import { AppShell } from "./shell/AppShell";
import { BrokenApp, BrokenPage } from "./shell/Broken";
import { devStop, hrefFor, lastBank, PAGES, REDIRECTS } from "./shell/pages";
import { SittingProvider } from "./sitting";
import { APP_NAME } from "./shell/appName";

/* Home: the last bank you opened, or how to set one up (the desktop app's first run until it is done). */
function Home() {
  const { banks, error } = useBanks();
  const desktop = useDesktopSettings();
  useScreen({ page: "home" });
  useEffect(() => { document.title = APP_NAME; }, []);
  // The first run, and a person with no bank left: the start makes or opens one (pages/SetupPage.tsx).
  if (desktop.view && !desktop.view.banks_problem && (!desktop.view.setup_done || !desktop.view.banks.length)) return <Navigate to="/setup/start" replace />;
  if (error) {
    return (
      <div className="page">
        <ErrorCard title="We couldn't list your banks." safe="Nothing was changed."
          actions={<Button onClick={() => window.location.reload()}>Try again</Button>} details={error.message} />
      </div>
    );
  }
  if (!banks) return <div className="page"><p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Opening…</p></div>;
  if (!banks.length) {
    return (
      <div className="page">
        <EmptyState title="No question bank is set up yet."
          text={<>A bank is a folder of questions kept online. README step 3 sets one up; the banks this app can open are listed in <code>question_banks.json</code>.</>} />
      </div>
    );
  }
  return <Navigate to={hrefFor("overview", { bank: lastBank(banks) })} replace />;
}

function NotFound() {
  useScreen({ page: "other" });
  return <div className="page"><EmptyState title="There is no page here." actions={<Button to="/">Go to your questions</Button>} /></div>;
}

/* The empty editor: for the person to fill in, or filling in by itself while an assistant writes (pages/WritingPage.tsx). */
function BlankQuestion() {
  return useSearchParams()[0].get("writing") ? <WritingPage /> : <EditorPage blank />;
}

/* Each page of the list (by its id) and the view that draws it. */
const VIEWS: Record<string, ReactElement> = {
  home: <Home />,
  overview: <OverviewPage />,
  questions: <BankPage />,
  question: <QuestionPage />,
  editor: <EditorPage />,
  plan: <PlanPage />,
  new_question: <NewQuestionPage />,
  blank_question: <BlankQuestion />,
  conversation: <ConversationPage />,
  materials: <MaterialsPage />,
  document: <DocumentPage />,
  set: <SetPage />,
  analysis: <AnalysisPage />,
  drafts: <DraftsPage />,
  requests: <RequestsPage />,
  request: <RequestPage />,
  batch: <BatchPage />,
  quizzes: <QuizzesPage />,
  quiz: <QuizPage />,
  quiz_editor: <QuizEditorPage />,
  new_quiz: <QuizEditorPage />,
  pipeline: <PipelinePage />,
  agents: <AgentsPage />,
  documentation: <AgentsPage />,
  rules: <RulesPage />,
  settings: <SettingsPage />,
  setup: <SetupPage />,
  design: <DesignPage />,
};

for (const page of PAGES) if (!VIEWS[page.id]) devStop(`the page "${page.id}" has no view in App.tsx`);

/* One route per address: a page's own and its other ones; two pages sharing one (Instructions and Reference pages) share its route. */
const ROUTES: RouteObject[] = [];
for (const page of PAGES) {
  for (const path of [page.path, ...(page.also ?? [])]) {
    if (!ROUTES.some((r) => r.path === path)) ROUTES.push({ path, element: VIEWS[page.id] });
  }
}

/* The frame every page sits in, with what all of them share. */
function Shell() {
  useEffect(tellWhenHere, []);
  return (
    <SittingProvider>
      <ChatProvider>
        <ToastProvider>
          <AppShell>
            <Outlet />
          </AppShell>
        </ToastProvider>
      </ChatProvider>
    </SittingProvider>
  );
}

const router = createBrowserRouter([{
  element: <Shell />,
  errorElement: <BrokenApp />,
  children: [{ errorElement: <BrokenPage />, children: [
    ...REDIRECTS.map((r): RouteObject => ({ path: r.from, element: <Navigate to={hrefFor(r.to)} replace /> })),
    ...ROUTES,
    { path: "*", element: <NotFound /> },
  ] }],
}]);

export function App() {
  return <RouterProvider router={router} />;
}
