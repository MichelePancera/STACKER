import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
// IBM Plex Sans and Mono, served by this app (no font CDN at runtime): Plex keeps l, 1 and I
// apart and draws a plain zero (log 2026-10-04, part 2).
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-sans/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "./styles/tokens.css";
import "./styles/components.css";
import "./styles/editor.css";
import "./styles/app.css";
import "./styles/settings.css";
// One stylesheet per place's pages (docs/ui_restructure.md 8.2: no two slices edit one file).
import "./styles/overview.css";
import "./styles/questions.css";
import "./styles/road.css";
import "./styles/todo.css";
import "./styles/moodle.css";
import "./styles/start.css";
import { App } from "./App";
import { applyTextSize, applyTheme } from "./settings/theme";
import { applyRememberedWidths } from "./components/ResizeHandle";

applyTheme();
applyTextSize();
applyRememberedWidths(); // the chat's and the preview's widths, as this browser last left them

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
