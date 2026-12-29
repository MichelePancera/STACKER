/*
 * desktop/src/rules.js: where the window may go and what leaves it.
 * Run with `npm test` in desktop/ (tests/test_desktop_shell.py, at the project root, runs it too).
 */

"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const rules = require("../src/rules");

const PORT = 51234;
const START = "file:///C:/app/desktop/src/start.html";

test("a folder on this computer's own disks, on Windows and on a Mac", () => {
  for (const ok of ["C:\\Users\\me\\bank", "d:/banks"]) assert.ok(rules.isLocalPath(ok, "win32"), ok);
  for (const no of ["\\\\server\\share", "//server/share", "/Users/me/bank", "bank", "", null])
    assert.equal(rules.isLocalPath(no, "win32"), false, String(no));
  for (const ok of ["/Users/me/bank", "/Volumes/USB/bank"]) assert.ok(rules.isLocalPath(ok, "darwin"), ok);
  for (const no of ["//server/share", "C:\\Users\\me", "bank", "", undefined])
    assert.equal(rules.isLocalPath(no, "darwin"), false, String(no));
});

test("a computer whose Downloads can't be found still opens the app", () => {
  const without = (...gone) => (name) => {
    if (gone.includes(name)) throw new Error(`Failed to get '${name}' path`);
    return `C:\\Users\\me\\${name}`;
  };
  assert.equal(rules.downloadsFolder(without()), "C:\\Users\\me\\downloads");
  assert.equal(rules.downloadsFolder(without("downloads")), "C:\\Users\\me\\home");
  assert.equal(rules.downloadsFolder(without("downloads", "home")), "");
});

test("only this launch's server is the app", () => {
  assert.ok(rules.isAppUrl(`http://127.0.0.1:${PORT}/`, PORT));
  assert.ok(rules.isAppUrl(`http://127.0.0.1:${PORT}/questions/a.xml?x=1#y`, PORT));
  for (const other of [
    `http://127.0.0.1:${PORT + 1}/`,          // another program on this machine
    `http://localhost:${PORT}/`,               // the server's own address is 127.0.0.1
    `https://127.0.0.1:${PORT}/`,
    `http://127.0.0.1:${PORT}.evil.example/`,  // looks like it, isn't
    `http://127.0.0.1.evil.example:${PORT}/`,
    `http://user:pw@127.0.0.1:${PORT}/`,
    `http://127.0.0.1/`,
    "not a url",
    "",
  ]) assert.equal(rules.isAppUrl(other, PORT), false, other);
  assert.equal(rules.isAppUrl(`http://127.0.0.1:${PORT}/`, null), false, "no port yet: nothing is the app");
});

test("web addresses go to the browser, anything else nowhere", () => {
  assert.equal(rules.mainFrameDecision("https://github.com/a/b", PORT, START), "browser");
  assert.equal(rules.mainFrameDecision("http://moodle.example.org/question/bank/importquestions/import.php", PORT, START), "browser");
  assert.equal(rules.mainFrameDecision(`http://127.0.0.1:${PORT}/settings`, PORT, START), "stay");
  assert.equal(rules.mainFrameDecision(`${START}?state=failed`, PORT, START), "stay");
  for (const other of ["file:///C:/Windows/System32/", "file:///C:/app/desktop/src/other.html", "javascript:alert(1)",
                       "ms-settings:", "data:text/html,hi", "about:blank", `http://127.0.0.1:${PORT + 1}/x`.replace("http:", "ftp:")])
    assert.equal(rules.mainFrameDecision(other, PORT, START), "block", other);
  assert.equal(rules.mainFrameDecision("https://user:pw@example.org/", PORT, START), "block");
});

test("the starting page is itself whatever case its drive letter is written in", () => {
  // Started from a "c:\..." folder, the shell's copy says c:, Chromium's address C: (2026-11-25).
  const lower = "file:///c:/app/desktop/src/start.html";
  assert.ok(rules.isStartPage(`${START}?state=failed`, lower));
  assert.ok(rules.isStartPage(`${lower}?state=failed`, START));
  assert.equal(rules.isStartPage("file:///D:/app/desktop/src/start.html", lower), false, "another drive");
  assert.equal(rules.isStartPage("file:///C:/app/desktop/src/other.html", lower), false, "another file");
});

test("new windows: the preview's own only, web addresses to the browser", () => {
  assert.equal(rules.newWindowDecision("https://github.com/login/device", PORT), "browser");
  assert.equal(rules.newWindowDecision("file:///C:/", PORT), "block");
  assert.equal(rules.newWindowDecision("about:blank", PORT), "block");
  // The student preview's own window (2026-10-14): exactly its page, on this server; any
  // other address, the app's included, still goes to the browser, as before.
  assert.equal(rules.newWindowDecision(`http://127.0.0.1:${PORT}/preview/window.html`, PORT), "app");
  assert.equal(rules.newWindowDecision(`http://127.0.0.1:${PORT}/preview/window.html?x=1`, PORT), "browser");
  assert.equal(rules.newWindowDecision(`http://127.0.0.1:${PORT}/preview/frame.html`, PORT), "browser");
  assert.equal(rules.newWindowDecision(`http://127.0.0.1:${PORT}/banks/x`, PORT), "browser");
  assert.equal(rules.newWindowDecision(`http://127.0.0.1:${PORT + 1}/preview/window.html`, PORT), "browser");
  assert.equal(rules.newWindowDecision(`http://127.0.0.1:${PORT}/preview/window.html`, null), "browser");
});

test("the preview's frame stays on the server or its own blank page", () => {
  assert.ok(rules.subFrameMayGo(`http://127.0.0.1:${PORT}/preview/frame.html`, PORT));
  assert.ok(rules.subFrameMayGo("about:blank", PORT));
  assert.ok(rules.subFrameMayGo("about:srcdoc", PORT));
  assert.equal(rules.subFrameMayGo("https://example.org/", PORT), false);
  assert.equal(rules.subFrameMayGo("file:///C:/", PORT), false);
});

test("permissions: the clipboard for the app's pages, nothing else", () => {
  assert.ok(rules.permissionAllowed("clipboard-sanitized-write", `http://127.0.0.1:${PORT}/`, PORT));
  assert.equal(rules.permissionAllowed("clipboard-sanitized-write", "https://example.org/", PORT), false);
  for (const p of ["media", "geolocation", "notifications", "clipboard-read", "openExternal", "fileSystem"])
    assert.equal(rules.permissionAllowed(p, `http://127.0.0.1:${PORT}/`, PORT), false, p);
});

test("the ready line", () => {
  const open = `http://127.0.0.1:${PORT}/desktop/open?key=abc`;
  assert.deepEqual(rules.parseReadyLine(`STACK_DESKTOP_READY {"port": ${PORT}, "open": "${open}"}`), { port: PORT, open });
  assert.equal(rules.parseReadyLine("INFO: Uvicorn running"), null);
  assert.equal(rules.parseReadyLine("STACK_DESKTOP_READY {not json"), null);
  // An "open" address that isn't this machine's server is not followed.
  assert.equal(rules.parseReadyLine(`STACK_DESKTOP_READY {"port": ${PORT}, "open": "https://example.org/"}`), null);
  assert.equal(rules.parseReadyLine(`STACK_DESKTOP_READY {"port": "${PORT}", "open": "${open}"}`), null);
});
