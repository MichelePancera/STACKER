/*
 * desktop/src/server.js: how long the server may take to be ready.
 * Run with `npm test` in desktop/ (tests/test_desktop_shell.py, at the project root, runs it too).
 */

"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const server = require("../src/server");

const WHERE = { resourcesPath: "C:\\app\\resources", projectRoot: "C:\\project", dataDir: "C:\\data" };

test("the installed app waits a minute; developing waits three (log, 2026-11-03)", () => {
  const installed = server.serverCommand({ ...WHERE, isPackaged: true, env: {} });
  assert.equal(installed.readyTimeoutMs, 60_000);
  for (const [platform, program] of [["win32", /stack-authoring-server\.exe$/], ["darwin", /stack-authoring-server$/]])
    assert.match(server.serverCommand({ ...WHERE, isPackaged: true, env: {}, platform }).command, program);

  const developing = server.serverCommand({ ...WHERE, isPackaged: false, env: {}, platform: "win32" });
  assert.equal(developing.command, "python");
  assert.equal(server.serverCommand({ ...WHERE, isPackaged: false, env: {}, platform: "darwin" }).command, "python3",
    "a Mac has python3, not python");
  assert.equal(server.serverCommand({ ...WHERE, isPackaged: false, env: { STACK_DESKTOP_PYTHON: "/v/bin/python" },
    platform: "darwin" }).command, "/v/bin/python");
  assert.equal(developing.readyTimeoutMs, 180_000);

  const packagedServerTried = server.serverCommand({ ...WHERE, isPackaged: false, env: { STACK_DESKTOP_SERVER_EXE: "C:\\b\\s.exe" } });
  assert.equal(packagedServerTried.readyTimeoutMs, 180_000, "still a developer's run");
});

test("the wait is said in words", () => {
  assert.equal(server.waitInWords(60_000), "a minute");
  assert.equal(server.waitInWords(180_000), "3 minutes");
  assert.equal(server.waitInWords(5_000), "5 s");
});

test("a server that never says it's ready is given up on after its own command's wait", { timeout: 15_000 }, async () => {
  // Prints nothing, and stops when its input closes, as the real server does with --watch-stdin.
  const spec = {
    command: process.execPath,
    args: ["-e", "process.stdin.resume(); process.stdin.on('end', () => process.exit(0));"],
    cwd: __dirname,
    readyTimeoutMs: 1_000,
  };
  const begun = Date.now();
  const { child, ready } = server.startServer(spec);
  await assert.rejects(ready, (problem) => {
    assert.equal(problem.reason, "timeout");
    assert.equal(problem.message, "The server didn't answer within 1 s.");
    return true;
  });
  assert.ok(Date.now() - begun < 10_000, "the command's wait, not the installed app's minute");
  if (child.exitCode === null) await new Promise((resolve) => child.once("exit", resolve));
});
