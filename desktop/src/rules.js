/*
 * Where the window may go, and what may leave it (docs/desktop_plan.md, step 5).
 * Pure functions, so desktop/tests/rules.test.js checks them without a window.
 *
 * The rules:
 * - The window shows this launch's server only: http://127.0.0.1:<port>, the
 *   port the server printed. Not "localhost" (the server's open address uses
 *   127.0.0.1, so nothing needs it), not another port of this machine.
 * - A link to the web (http or https) opens in the person's browser; anything
 *   else (file:, javascript:, a custom scheme) goes nowhere.
 * - The student preview (a sandboxed frame) may show this server's pages and
 *   its own blank or srcdoc page, nothing else.
 * - The app's own windows open on one page only: /preview/window.html on this
 *   server, nothing else. It holds the student preview or the chat, one window
 *   each (Michele, 2026-10-14; the chat's, issue #18).
 */

"use strict";

/* The URL, parsed; null for one that isn't a URL at all. */
function parse(url) {
  try {
    return new URL(String(url));
  } catch {
    return null;
  }
}

/* A page of this launch's server: http, 127.0.0.1, exactly this port. */
function isAppUrl(url, port) {
  const u = parse(url);
  if (!u || !Number.isInteger(port)) return false;
  return u.protocol === "http:" && u.hostname === "127.0.0.1" && u.port === String(port)
    && u.username === "" && u.password === "";
}

/* An address for the person's browser: http or https with a host, and no user name or password in it. */
function isWebAddress(url) {
  const u = parse(url);
  return !!u && (u.protocol === "http:" || u.protocol === "https:") && u.hostname !== ""
    && u.username === "" && u.password === "";
}

/*
 * A file URL's path with its drive letter in capitals ("/c:/x" -> "/C:/x"). Chromium writes the page's
 * address that way, while the shell's own copy keeps the letter it was started with: launched from a
 * "c:\..." folder, every button of the starting page was refused (2026-11-25, found by the shell's test).
 */
function filePath(u) {
  return u.pathname.replace(/^\/([a-z]):/, (_all, letter) => `/${letter.toUpperCase()}:`);
}

/* The shell's own starting page (a file in desktop/src), whatever its ?state=. */
function isStartPage(url, startPageUrl) {
  const u = parse(url);
  const start = parse(startPageUrl);
  return !!u && !!start && u.protocol === "file:" && start.protocol === "file:" && filePath(u) === filePath(start);
}

/*
 * What to do when the window's page tries to go to `url`, by a link, a
 * redirect or a script: "stay" (let it), "browser" (send it to the person's
 * browser instead) or "block".
 */
function mainFrameDecision(url, port, startPageUrl) {
  if (isAppUrl(url, port) || isStartPage(url, startPageUrl)) return "stay";
  return isWebAddress(url) ? "browser" : "block";
}

/*
 * A frame inside the page (the student preview) going to `url`: this server,
 * or its own blank or srcdoc page. Never to the browser: a question's own
 * script could otherwise open it again and again.
 */
function subFrameMayGo(url, port) {
  return isAppUrl(url, port) || url === "about:blank" || url === "about:srcdoc";
}

/* The page a part (the student preview, the chat) opens in a window of its own (webapp/web/src/shell/Keep.tsx's KEPT_WINDOW_PAGE). */
const PREVIEW_WINDOW_PATH = "/preview/window.html";

/*
 * What the page may open in a new window: "app" for a part's own window, the
 * preview's or the chat's (exactly its page, on this server), "browser" for a web address,
 * "block" for anything else.
 */
function newWindowDecision(url, port) {
  const u = parse(url);
  if (u && isAppUrl(url, port) && u.pathname === PREVIEW_WINDOW_PATH && u.search === "" && u.hash === "") return "app";
  return isWebAddress(url) ? "browser" : "block";
}

/*
 * The one permission a page of the app gets: writing to the clipboard (the
 * Copy buttons). No camera, microphone, location, notifications, and so on.
 */
const ALLOWED_PERMISSIONS = new Set(["clipboard-sanitized-write"]);

function permissionAllowed(permission, requestingUrl, port) {
  return ALLOWED_PERMISSIONS.has(permission) && isAppUrl(requestingUrl, port);
}

/*
 * The server's ready line: READY_PREFIX and JSON {port, open}
 * (webapp/server/desktop.py's ready_line). Answers {port, open}, or null for
 * any other line, or one whose address isn't this machine's.
 */
const READY_PREFIX = "STACK_DESKTOP_READY ";

function parseReadyLine(line) {
  if (typeof line !== "string" || !line.startsWith(READY_PREFIX)) return null;
  let details;
  try {
    details = JSON.parse(line.slice(READY_PREFIX.length));
  } catch {
    return null;
  }
  if (!details || !Number.isInteger(details.port) || typeof details.open !== "string") return null;
  if (!isAppUrl(details.open, details.port)) return null;
  return { port: details.port, open: details.open };
}

/*
 * A path on one of this computer's own disks, by its spelling only (whether it exists is main.js's question).
 * Windows: a drive letter (C:\...), never a network path (\\server\share): asking about one sends
 * Windows' sign-in to that server. A Mac or Linux: an absolute path (/Users/...), not one starting with //.
 */
function isLocalPath(folder, platform) {
  if (typeof folder !== "string") return false;
  if (platform === "win32") return /^[A-Za-z]:[\\/]/.test(folder);
  return folder.startsWith("/") && !folder.startsWith("//");
}

/*
 * Update (update.js): the only files the page may ask the shell to download and install. A STACKER release file
 * for this system (packaging/build_app.py's names), from STACKER's own release pages (the mirror's GitHub release,
 * where the files are kept, or Forgejo's), with a SHA-256 to check it by. Anything else is refused.
 */
const UPDATE_SOURCES = [
  "https://github.com/MichelePancera/STACKER/releases/download/",
  "https://git.idems.international/IDEMSInternational/STACKER/releases/download/",
];
const UPDATE_NAMES = {
  win32: /^STACKER-Setup-\d+\.\d+\.\d+\.exe$/,
  darwin: /^STACKER-\d+\.\d+\.\d+-Mac-(Apple-silicon|Intel)\.dmg$/,
};

function updateAllowed(download, platform) {
  if (!download || typeof download !== "object") return false;
  const { name, url, sha256 } = download;
  const pattern = UPDATE_NAMES[platform];
  if (!pattern || typeof name !== "string" || !pattern.test(name)) return false;
  if (typeof sha256 !== "string" || !/^[0-9a-fA-F]{64}$/.test(sha256)) return false;
  const u = parse(url);
  if (!u || u.protocol !== "https:" || u.username || u.password || u.search || u.hash) return false;
  const source = UPDATE_SOURCES.find((s) => u.href.startsWith(s));
  // After the release pages' address, exactly "<tag>/<name>": v1.2.3/STACKER-Setup-1.2.3.exe.
  return !!source && u.href.slice(source.length) === `v${name.match(/\d+\.\d+\.\d+/)[0]}/${name}`;
}

/*
 * Where a download is offered first: Downloads, else the person's home folder. Electron throws when Windows can't
 * find Downloads (deleted, or moved to a drive that isn't there), and that kept the window from ever opening,
 * with nothing said (2026-12-29).
 */
function downloadsFolder(getPath) {
  for (const name of ["downloads", "home"]) {
    try {
      return getPath(name);
    } catch {
      // the next one
    }
  }
  return "";
}

module.exports = {
  isAppUrl, isWebAddress, isStartPage, mainFrameDecision, subFrameMayGo, newWindowDecision,
  permissionAllowed, parseReadyLine, READY_PREFIX, isLocalPath, updateAllowed, UPDATE_SOURCES, downloadsFolder,
};
