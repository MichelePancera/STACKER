/*
 * Starting and stopping the app's server (webapp/server/desktop.py), as its
 * contract asks:
 * - started with --data-dir (the person's folder) and --watch-stdin;
 * - ready when it prints one line, READY_PREFIX + {port, open}: "open" is the
 *   address that hands the window this launch's key, so it is never printed
 *   or written to a log here;
 * - stopped by closing its standard input; one that hasn't stopped within
 *   STOP_GRACE_MS is killed, with every program it started.
 */

"use strict";

const { spawn, spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const { parseReadyLine, READY_PREFIX } = require("./rules");

// The server program inside the installed app (step 6 puts packaging/build_server.py's folder there).
const SERVER_NAME = "stack-authoring-server";   // on Windows, with ".exe"

// How long the server gets to print its ready line (the mockup's "didn't start": a minute).
const READY_TIMEOUT_MS = 60_000;

// The same when developing (`npm start`), where the server runs from the
// project's own Python files and can be much slower: a colleague's, in a
// folder OneDrive syncs, took 62 s (log, 2026-11-03).
const DEV_READY_TIMEOUT_MS = 180_000;

// How long it gets to stop once its input is closed: the server's own 3 s for
// open connections (desktop.py's SHUTDOWN_GRACE_SECONDS), plus room to spare.
const STOP_GRACE_MS = 8_000;

// How many of the server's last lines before the ready line are kept for the log.
const KEPT_LINES = 40;

/*
 * The command that starts the server.
 * - The installed app: its own server program, which carries the pages, git and gh.
 * - Developing (`npm start` in desktop/): `python -m webapp.server.desktop`
 *   from this project, with the built pages (webapp/web/dist). Three
 *   settings for that case only: STACK_DESKTOP_PYTHON (which Python),
 *   STACK_DESKTOP_SERVER_EXE (try the packaged server instead) and
 *   STACK_DESKTOP_PAGES (other built pages).
 * Each comes with how long it may take to be ready (readyTimeoutMs).
 */
function serverCommand({ isPackaged, resourcesPath, projectRoot, dataDir, env, platform = process.platform }) {
  const common = ["--data-dir", dataDir, "--watch-stdin"];
  if (isPackaged) {
    const folder = path.join(resourcesPath, "server");
    const program = platform === "win32" ? `${SERVER_NAME}.exe` : SERVER_NAME;
    return { command: path.join(folder, program), args: common, cwd: folder, readyTimeoutMs: READY_TIMEOUT_MS };
  }
  if (env.STACK_DESKTOP_SERVER_EXE) {
    return { command: env.STACK_DESKTOP_SERVER_EXE, args: common, cwd: path.dirname(env.STACK_DESKTOP_SERVER_EXE),
      readyTimeoutMs: DEV_READY_TIMEOUT_MS };
  }
  const pages = env.STACK_DESKTOP_PAGES || path.join(projectRoot, "webapp", "web", "dist");
  return {
    // A Mac's Python is python3: there is no plain `python` unless a person adds one.
    command: env.STACK_DESKTOP_PYTHON || (platform === "win32" ? "python" : "python3"),
    args: ["-m", "webapp.server.desktop", ...common, "--pages", pages],
    cwd: projectRoot,
    readyTimeoutMs: DEV_READY_TIMEOUT_MS,
  };
}

/* A wait said in words, for the shell's log: "a minute", "3 minutes", "5 s". */
function waitInWords(ms) {
  if (ms < 60_000) return `${Math.round(ms / 1000)} s`;
  const minutes = Math.round(ms / 60_000);
  return minutes === 1 ? "a minute" : `${minutes} minutes`;
}

/* Calls `onLine` with each line of `stream`, without its line ending. */
function eachLine(stream, onLine) {
  let pending = "";
  stream.setEncoding("utf8");
  stream.on("data", (chunk) => {
    pending += chunk;
    const lines = pending.split("\n");
    pending = lines.pop();
    for (const line of lines) onLine(line.replace(/\r$/, ""));
  });
  stream.on("end", () => {
    if (pending) onLine(pending.replace(/\r$/, ""));
    pending = "";
  });
}

/*
 * Starts the server. Answers at once {child, ready}: `child` so the shell can
 * stop a server that is still starting, and `ready`, which gives {port, open}
 * once the ready line comes, or fails with a StartProblem.
 */
function startServer(spec, { timeoutMs = spec.readyTimeoutMs || READY_TIMEOUT_MS } = {}) {
  const env = { ...process.env, PYTHONIOENCODING: "utf-8", PYTHONUNBUFFERED: "1" };
  // VS Code's terminals set this; the server doesn't need it, and nothing it starts should see it.
  delete env.ELECTRON_RUN_AS_NODE;
  const child = spawn(spec.command, spec.args, {
    cwd: spec.cwd, env, stdio: ["pipe", "pipe", "pipe"], windowsHide: true,
  });
  const lastLines = [];
  const keep = (line) => {
    // The ready line carries the key: it is never kept, whichever stream it came on.
    if (line.includes(READY_PREFIX.trim())) return;
    lastLines.push(line.slice(0, 2000));
    if (lastLines.length > KEPT_LINES) lastLines.shift();
  };

  const ready = new Promise((resolve, reject) => {
    let settled = false;
    const fail = (reason, message) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      reject(new StartProblem(reason, message, lastLines.slice()));
    };
    const timer = setTimeout(() => {
      fail("timeout", `The server didn't answer within ${waitInWords(timeoutMs)}.`);
      stopServer(child);
    }, timeoutMs);

    eachLine(child.stdout, (line) => {
      const details = parseReadyLine(line);
      if (details && !settled) {
        settled = true;
        clearTimeout(timer);
        resolve(details);
      } else {
        keep(line);
      }
    });
    eachLine(child.stderr, keep);
    child.stdin.on("error", () => undefined);   // a server that died early: writing nothing, nothing to report
    child.on("error", (error) => fail("exited", `The server couldn't be started: ${error.message}`));
    // "close" comes after the server's output has all been read, so its last words are kept.
    child.on("close", (code) => {
      if (settled) return;
      // desktop.py stops with 2 and one line naming settings.env when it can't read that file.
      const settingsLine = code === 2 ? lastLines.find((line) => line.includes("settings.env")) : undefined;
      if (settingsLine) fail("settings", settingsLine.trim());
      else fail("exited", `The server stopped while starting (exit code ${code}).`);
    });
  });
  return { child, ready };
}

class StartProblem extends Error {
  /* reason: "timeout", "exited" or "settings"; lastLines: the server's last lines, for the shell's log. */
  constructor(reason, message, lastLines) {
    super(message);
    this.reason = reason;
    this.lastLines = lastLines;
  }
}

const hasExited = (child) => child.exitCode !== null || child.signalCode !== null;

/* Ends `child` and every program it started (git, gh; with a venv's python.exe, the real Python too). */
function killTree(child) {
  if (process.platform === "win32") {
    spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { windowsHide: true, stdio: "ignore" });
  } else {
    child.kill("SIGKILL");
  }
}

/*
 * Stops the server the way its contract says: close its standard input,
 * wait up to `graceMs`, then kill it. Answers "stopped", "killed" or
 * "already" (it had stopped by itself).
 */
function stopServer(child, { graceMs = STOP_GRACE_MS } = {}) {
  return new Promise((resolve) => {
    if (hasExited(child)) {
      resolve("already");
      return;
    }
    let killed = false;
    let timer = null;
    child.once("exit", () => {
      clearTimeout(timer);
      resolve(killed ? "killed" : "stopped");
    });
    try {
      child.stdin.end();
    } catch {
      // its input was already closed: the wait below still applies
    }
    timer = setTimeout(() => {
      killed = true;
      killTree(child);
      // In case the exit is never reported, don't hold the shell's quit for ever.
      setTimeout(() => resolve("killed"), 2_000);
    }, graceMs);
  });
}

/*
 * The shell's own log, <data-dir>/logs/shell.log: when the server started,
 * was ready, stopped. As a last guard, anything that looks like a key in an
 * address (key=...) is cut out before a line is written.
 */
function shellLog(dataDir) {
  const folder = path.join(dataDir, "logs");
  const file = path.join(folder, "shell.log");
  try {
    fs.mkdirSync(folder, { recursive: true });
    if (fs.existsSync(file) && fs.statSync(file).size > 1_000_000) fs.renameSync(file, `${file}.1`);
  } catch {
    // no log is better than no app
  }
  return (text) => {
    const line = `${new Date().toISOString()} ${String(text).replace(/key=[^\s&"']*/g, "key=(hidden)")}\n`;
    try {
      fs.appendFileSync(file, line, "utf8");
    } catch {
      // as above
    }
  };
}

module.exports = {
  serverCommand, startServer, stopServer, shellLog, waitInWords, StartProblem,
  SERVER_NAME, READY_TIMEOUT_MS, DEV_READY_TIMEOUT_MS, STOP_GRACE_MS,
};
