/*
 * The app's window and what it may do (docs/desktop_plan.md, step 5): the
 * rules of rules.js applied to Electron. Pages get no Node (context
 * isolation, sandbox, no node integration); the window shows this launch's
 * server and the shell's starting page only; web links go to the person's
 * browser; downloads ask where to save. The other windows are the student
 * preview's own and the chat's own, under the same rules.
 */

"use strict";

const path = require("path");
const { app, BrowserWindow, Menu, screen } = require("electron");
const rules = require("./rules");

const START_PAGE = path.join(__dirname, "start.html");

/*
 * The window. `devTools` only while developing (the installed app has none).
 * Its size: 1440 x 900, or the screen's work area if that is smaller.
 */
function createWindow({ devTools }) {
  const area = screen.getPrimaryDisplay().workAreaSize;
  return new BrowserWindow({
    width: Math.min(1440, area.width),
    height: Math.min(900, area.height),
    minWidth: 960,
    minHeight: 640,
    title: app.getName(),   // package.json's productName
    show: false,
    autoHideMenuBar: true,
    webPreferences: { ...safeWebPreferences(devTools), preload: path.join(__dirname, "preload.js") },
  });
}

/*
 * A part's own window (Michele, 2026-10-14): the student preview's or the
 * chat's (issue #18); the app moves the part in and keeps it
 * (webapp/web/src/shell/Keep.tsx). Its size is the one the page asks for in
 * window.open (760 x 900 for the preview, 520 x 900 for the chat). The same
 * rules as the main window, without the shell's preload: the page needs
 * nothing of it.
 */
function ownWindowOptions(devTools) {
  return {
    minWidth: 420,
    minHeight: 400,
    autoHideMenuBar: true,
    webPreferences: safeWebPreferences(devTools),
  };
}

/* What every window's pages get: no Node, isolated, sandboxed. */
function safeWebPreferences(devTools) {
  return {
    contextIsolation: true,
    sandbox: true,
    nodeIntegration: false,
    nodeIntegrationInSubFrames: false,
    nodeIntegrationInWorker: false,
    webviewTag: false,
    navigateOnDragDrop: false,   // a file dropped on the window would otherwise replace the app
    spellcheck: false,
    devTools,
  };
}

/*
 * The rules for every page the app ever shows (app.on("web-contents-created")).
 * `currentPort()` is this launch's server port, or null while it starts;
 * `openInBrowser(url)` sends a web address to the person's browser.
 */
function guardContents(contents, { currentPort, startPageUrl, openInBrowser, log, devTools }) {
  // Any frame going anywhere: a link, a script, a form.
  contents.on("will-frame-navigate", (event) => {
    const { url, isMainFrame } = event;
    if (!isMainFrame) {
      if (!rules.subFrameMayGo(url, currentPort())) {
        event.preventDefault();
        log("blocked: a frame inside the page tried to leave the app");
      }
      return;
    }
    const decision = rules.mainFrameDecision(url, currentPort(), startPageUrl);
    if (decision === "stay") return;
    event.preventDefault();
    if (decision === "browser") openInBrowser(url);
    else log("blocked: the page tried to go to an address that is not a web page");
  });
  // A redirect lands somewhere else than where the navigation began.
  contents.on("will-redirect", (event) => {
    const allowed = event.isMainFrame
      ? rules.mainFrameDecision(event.url, currentPort(), startPageUrl) === "stay"
      : rules.subFrameMayGo(event.url, currentPort());
    if (!allowed) {
      event.preventDefault();
      log("blocked: a redirect out of the app");
    }
  });
  // New windows: a part's own (the preview's, the chat's), else none of the app's; a web address opens in the browser.
  contents.setWindowOpenHandler(({ url }) => {
    const decision = rules.newWindowDecision(url, currentPort());
    if (decision === "app") return { action: "allow", overrideBrowserWindowOptions: ownWindowOptions(!!devTools) };
    if (decision === "browser") openInBrowser(url);
    else log("blocked: the page tried to open a window that is not a web page");
    return { action: "deny" };
  });
  contents.on("will-attach-webview", (event) => event.preventDefault());

  // Right-click in a text field: Cut, Copy, Paste, Select all (Electron has no menu of its own).
  contents.on("context-menu", (_event, params) => {
    const flags = params.editFlags;
    const items = params.isEditable
      ? [
          { role: "cut", enabled: flags.canCut },
          { role: "copy", enabled: flags.canCopy },
          { role: "paste", enabled: flags.canPaste },
          { type: "separator" },
          { role: "selectAll", enabled: flags.canSelectAll },
        ]
      : params.selectionText ? [{ role: "copy", enabled: flags.canCopy }] : [];
    if (items.length) Menu.buildFromTemplate(items).popup({ window: BrowserWindow.fromWebContents(contents) ?? undefined });
  });
}

/*
 * The window's session: permissions (the clipboard for the Copy buttons,
 * nothing else) and downloads (Download for Moodle asks where to save).
 * `record` is the test recorder, or null.
 */
function guardSession(ses, { currentPort, downloadsFolder, record, log }) {
  ses.setPermissionRequestHandler((_contents, permission, callback, details) => {
    callback(rules.permissionAllowed(permission, details.requestingUrl, currentPort()));
  });
  ses.setPermissionCheckHandler((_contents, permission, requestingOrigin, details) =>
    rules.permissionAllowed(permission, (details && details.requestingUrl) || requestingOrigin, currentPort()));

  ses.on("will-download", (event, item, contents) => {
    if (!contents || !rules.isAppUrl(contents.getURL(), currentPort())) {
      event.preventDefault();
      log("blocked: a download that didn't come from the app");
      return;
    }
    const name = item.getFilename();
    if (record) {
      record("download", name);
      event.preventDefault();
      return;
    }
    // No save path set: Electron shows the Save As dialog with these options.
    const isXml = path.extname(name).toLowerCase() === ".xml";
    item.setSaveDialogOptions({
      title: isXml ? "Save for Moodle" : "Save the file",
      defaultPath: path.join(downloadsFolder, name),
      filters: isXml ? [{ name: "Moodle XML", extensions: ["xml"] }, { name: "All files", extensions: ["*"] }] : [],
    });
  });
}

module.exports = { createWindow, guardContents, guardSession, START_PAGE };
