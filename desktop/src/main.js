/*
 * The desktop shell (docs/desktop_plan.md, step 5): starts the app's server,
 * waits for it to answer, opens the window on it, and stops it when the app
 * closes. One copy open at a time.
 *
 *   cd desktop && npm start                 developing: runs `python -m webapp.server.desktop`
 *   electron . --data-dir=C:\some\folder    another person's folder (the tests use this)
 *
 * The person's folder (%APPDATA%\STACK Authoring unless --data-dir names
 * another) is the server's: settings.env, the banks list, logs\. The
 * window's own files (Chromium's cache and cookies) go in its window\
 * folder, so they never mix with the settings, and one copy per folder is
 * the rule.
 *
 * The address the server prints to open the app carries this launch's key:
 * nothing here prints it or writes it to a log.
 */

"use strict";

const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { app, dialog, ipcMain, Menu, net, session, shell } = require("electron");
const rules = require("./rules");
const { serverCommand, startServer, stopServer, shellLog } = require("./server");
const { createWindow, guardContents, guardSession, START_PAGE } = require("./window");
const { downloadChecked, windowsInstallCommand } = require("./update");

const APP_FOLDER_NAME = "STACK Authoring";   // webapp/server/desktop.py's APP_FOLDER_NAME
const PROJECT_ROOT = path.resolve(__dirname, "..", "..");

const dataDir = path.resolve(app.commandLine.getSwitchValue("data-dir") || path.join(app.getPath("appData"), APP_FOLDER_NAME));
const logsDir = path.join(dataDir, "logs");
const settingsFile = path.join(dataDir, "settings.env");
const startPageUrl = pathToFileURL(START_PAGE).href;

// Must come before anything uses userData, the single-copy lock included.
app.setPath("userData", path.join(dataDir, "window"));
app.enableSandbox();

const log = shellLog(dataDir);

/*
 * For the automatic test only (tests/test_desktop_shell.py): with
 * STACK_DESKTOP_TEST_RECORD naming a file, opening the browser, Explorer or
 * a download is written there, one JSON line each, instead of done. It can
 * only stop actions, never add one.
 */
const recordFile = process.env.STACK_DESKTOP_TEST_RECORD || "";
const record = recordFile
  ? (kind, value) => fs.appendFileSync(recordFile, JSON.stringify({ kind, value }) + "\n", "utf8")
  : null;

let win = null;
let server = null;      // {child, port} while the server runs
let port = null;        // this launch's port, once the server is ready
let starting = false;
let quitting = false;
let serverDone = false; // the server has been stopped: quitting may go ahead
let reopen = false;     // opened again while this copy was closing: start afresh once it has
let updating = false;   // Update is downloading
let installer = null;   // Windows: the checked installer to run once the app and its server have closed

const currentPort = () => port;

function openInBrowser(url) {
  if (!rules.isWebAddress(url)) return;
  if (record) record("browser", url);
  else void shell.openExternal(url);
}

/* The starting page in one of its states: starting, failed, settings, stopped. */
function showStart(state, message = "") {
  if (!win || win.isDestroyed()) return;
  win.loadFile(START_PAGE, { query: { state, message, logs: logsDir, settings: settingsFile } })
    .catch((problem) => log(`the starting page didn't open: ${problem.message}`));
}

/* Starts the server and opens the app on it; on a problem, the starting page says what happened. */
async function launch() {
  if (starting || server || quitting) return;
  starting = true;
  showStart("starting");
  const begun = Date.now();
  try {
    const spec = serverCommand({ isPackaged: app.isPackaged, resourcesPath: process.resourcesPath, projectRoot: PROJECT_ROOT, dataDir, env: process.env });
    log(`starting the server: ${path.basename(spec.command)} ${spec.args.filter((a) => a.startsWith("-")).join(" ")}`);
    // Inside the try: starting can fail at once (Windows refuses to start a .cmd file this way).
    const { child, ready } = startServer(spec);
    server = { child, port: null };
    // A server that ran ends with "exit"; a program that never started reports only "error" and
    // "close" (review, 2026-10-08: Try again did nothing after a missing server program).
    let gone = false;
    const whenGone = (how) => {
      if (gone) return;
      gone = true;
      log(`the server stopped (${how})`);
      if (server && server.child === child) {
        const wasReady = port !== null;
        server = null;
        port = null;
        // Stopped by itself while the app was open: say so instead of leaving a window that can't reach it.
        if (wasReady && !quitting) showStart("stopped");
      }
    };
    child.on("exit", (code) => whenGone(`exit code ${code}`));
    child.on("close", (code) => whenGone(`exit code ${code}`));
    child.on("error", (error) => whenGone(error.message));

    const details = await ready;
    if (quitting) return;
    port = details.port;
    server.port = details.port;
    log(`the server is ready on port ${details.port} after ${((Date.now() - begun) / 1000).toFixed(1)} s`);
    await win.loadURL(details.open);
  } catch (problem) {
    if (problem && problem.reason) {
      log(`the server didn't start (${problem.reason}): ${problem.message}`);
      for (const line of problem.lastLines || []) log(`  server: ${line}`);
      if (!quitting) showStart(problem.reason === "settings" ? "settings" : "failed", problem.reason === "settings" ? problem.message : "");
    } else if (port === null) {
      log(`the server couldn't be started: ${problem && problem.message}`);
      if (!quitting) showStart("failed");
    } else {
      log(`the window couldn't open the app: ${problem && problem.message}`);
    }
  } finally {
    starting = false;
  }
}

/* A request from the app's own top page (never the preview's frame, never another page). */
function sentByApp(event) {
  const frame = event.senderFrame;
  return !!win && !win.isDestroyed() && event.sender === win.webContents && !!frame && frame.parent === null
    && rules.isAppUrl(frame.url, port);
}

function sentByStartPage(event) {
  const frame = event.senderFrame;
  return !!win && !win.isDestroyed() && event.sender === win.webContents && !!frame && frame.parent === null
    && rules.isStartPage(frame.url, startPageUrl);
}

/* A folder on one of this computer's disks (rules.isLocalPath: C:\... on Windows, /... on a Mac), that exists. */
function isLocalFolder(folder) {
  if (!rules.isLocalPath(folder, process.platform)) return false;
  try {
    return fs.statSync(folder).isDirectory();
  } catch {
    return false;
  }
}

function refuse(message) {
  throw new Error(message);
}

function listenToPages() {
  ipcMain.handle("desktop:pick-folder", async (event, startIn) => {
    if (!sentByApp(event)) refuse("Not allowed.");
    const result = await dialog.showOpenDialog(win, {
      title: "Choose a folder",
      properties: ["openDirectory"],
      defaultPath: isLocalFolder(startIn) ? startIn : undefined,
    });
    return result.canceled || !result.filePaths.length ? null : result.filePaths[0];
  });
  ipcMain.handle("desktop:open-folder", async (event, folder) => {
    if (!sentByApp(event)) refuse("Not allowed.");
    if (!isLocalFolder(folder)) refuse("That folder isn't on this computer.");
    if (record) {
      record("folder", folder);
      return;
    }
    const problem = await shell.openPath(folder);
    if (problem) refuse(problem);
  });
  ipcMain.handle("desktop:open-external", async (event, url) => {
    if (!sentByApp(event)) refuse("Not allowed.");
    if (!rules.isWebAddress(url)) refuse("Only web addresses (http or https) open in the browser.");
    openInBrowser(url);
  });

  // Update (update.js): only a STACKER release file with its SHA-256 (rules.updateAllowed).
  ipcMain.handle("desktop:update", async (event, download) => {
    if (!sentByApp(event)) refuse("Not allowed.");
    if (!rules.updateAllowed(download, process.platform)) refuse("That isn't a STACKER release file.");
    if (updating || installer) refuse("The new version is already downloading.");
    if (record) {
      record("update", download.name);
      return "recorded";
    }
    updating = true;
    const mac = process.platform === "darwin";
    const file = path.join(mac ? rules.downloadsFolder((name) => app.getPath(name)) : path.join(app.getPath("temp"), "STACKER-update"), download.name);
    try {
      log(`Update: downloading ${download.name}`);
      await downloadChecked({
        url: download.url, sha256: download.sha256, file, fetchImpl: (url) => net.fetch(url),
        onProgress: (done, total) => { if (!event.sender.isDestroyed()) event.sender.send("desktop:update-progress", { done, total }); },
      });
    } catch (problem) {
      log(`Update: ${problem.message}`);
      refuse(`Couldn't download the new version: ${problem.message}`);
    } finally {
      updating = false;
    }
    log(`Update: ${download.name} downloaded and checked`);
    if (mac) {
      const problem = await shell.openPath(file);
      if (problem) refuse(`The new version is in Downloads, but couldn't be opened: ${problem}`);
      await dialog.showMessageBox(win, {
        type: "info", buttons: ["OK"], noLink: true, title: app.getName(), message: "Drag STACKER onto Applications",
        detail: "The new version is open in a Finder window. Drag STACKER onto Applications, choose Replace, then open STACKER again. STACKER closes now.",
      });
    } else {
      installer = file;
    }
    app.quit();
    return "closing";
  });

  ipcMain.handle("start:retry", (event) => {
    if (!sentByStartPage(event)) refuse("Not allowed.");
    void launch();
  });
  ipcMain.handle("start:open-log-folder", async (event) => {
    if (!sentByStartPage(event)) refuse("Not allowed.");
    fs.mkdirSync(logsDir, { recursive: true });
    if (record) record("folder", logsDir);
    else await shell.openPath(logsDir);
  });
  ipcMain.handle("start:show-settings-file", (event) => {
    if (!sentByStartPage(event)) refuse("Not allowed.");
    if (record) record("show", settingsFile);
    else shell.showItemInFolder(settingsFile);
  });
}

// --- One copy at a time --------------------------------------------------------

if (!app.requestSingleInstanceLock()) {
  // Another copy holds this folder: it comes to the front (below), and this one ends without a window.
  app.quit();
} else {
  app.on("second-instance", () => {
    // Reopened while this copy closes (its server takes a few seconds to stop): it starts again after.
    if (quitting) {
      reopen = true;
      return;
    }
    if (!win || win.isDestroyed()) return;
    if (win.isMinimized()) win.restore();
    win.show();
    win.focus();
  });

  app.on("web-contents-created", (_event, contents) => {
    guardContents(contents, { currentPort, startPageUrl, openInBrowser, log, devTools: !app.isPackaged });
  });

  app.whenReady().then(async () => {
    // No menu bar on Windows. A Mac needs one: without its Edit menu, Cmd+C, Cmd+V and Cmd+Q do nothing.
    Menu.setApplicationMenu(process.platform === "darwin"
      ? Menu.buildFromTemplate([{ role: "appMenu" }, { role: "editMenu" }, { role: "windowMenu" }])
      : null);
    const ses = session.defaultSession;
    guardSession(ses, { currentPort, downloadsFolder: rules.downloadsFolder((name) => app.getPath(name)), record, log });
    // Each launch has a new key and port; the cookies of earlier ones are useless.
    await ses.clearStorageData({ storages: ["cookies"] }).catch(() => undefined);
    listenToPages();

    win = createWindow({ devTools: !app.isPackaged });
    win.once("ready-to-show", () => win.show());
    win.webContents.on("render-process-gone", (_event, details) => {
      log(`the page stopped (${details.reason}); reloading it`);
      if (!quitting && !win.isDestroyed()) win.webContents.reload();
    });
    win.on("closed", () => { win = null; });
    // A page that asks to stay (the editor, with changes not saved): Electron shows no question of its
    // own and just keeps the window open, so closing it did nothing (review, 2026-10-08). Ask as a browser
    // would; with the server gone, nothing can be saved, so the page goes without asking.
    win.webContents.on("will-prevent-unload", (event) => {
      if (!server || port === null) {
        event.preventDefault();
        return;
      }
      let leave;
      if (record) {
        record("asked-to-leave", "Leave");
        leave = true;
      } else {
        leave = dialog.showMessageBoxSync(win, {
          type: "question", buttons: ["Leave", "Stay"], defaultId: 1, cancelId: 1, noLink: true,
          title: app.getName(), message: "Leave without saving?", detail: "Changes you haven't saved will be lost.",
        }) === 0;
      }
      if (leave) event.preventDefault();
    });
    void launch();
  });

  app.on("window-all-closed", () => app.quit());

  // Quitting waits for the server to stop (its input closed, then killed if it lingers).
  app.on("before-quit", (event) => {
    if (serverDone) return;
    event.preventDefault();
    if (quitting) return;
    quitting = true;
    const child = server && server.child;
    const stopping = child ? stopServer(child) : Promise.resolve("none");
    stopping.then((how) => {
      log(how === "killed" ? "the server didn't stop in time and was ended" : `quitting (server: ${how})`);
      serverDone = true;
      if (installer) {
        // Update on Windows: the installer replaces this copy silently and opens it again (update.js).
        const { command, args } = windowsInstallCommand(installer);
        log(`Update: running the installer ${path.basename(command)}`);
        spawn(command, args, { detached: true, stdio: "ignore" }).unref();
      } else if (reopen) app.relaunch();
      app.quit();
    });
  });
}
