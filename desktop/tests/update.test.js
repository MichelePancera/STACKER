/*
 * Update: which files the page may ask the shell to install (rules.updateAllowed), and the download that is kept
 * only when its SHA-256 matches (update.js). Run with `npm test` in desktop/.
 */

"use strict";

const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");
const test = require("node:test");
const assert = require("node:assert/strict");
const rules = require("../src/rules");
const { downloadChecked, windowsInstallCommand } = require("../src/update");

const GH = "https://github.com/MichelePancera/STACKER/releases/download/";
const FORGE = "https://git.idems.international/IDEMSInternational/STACKER/releases/download/";
const SHA = "a".repeat(64);
const exe = (url, name = "STACKER-Setup-0.3.2.exe", sha256 = SHA) => ({ name, url, sha256 });

test("a STACKER release file for this system, from STACKER's release pages, is allowed", () => {
  assert.equal(rules.updateAllowed(exe(`${GH}v0.3.2/STACKER-Setup-0.3.2.exe`), "win32"), true);
  assert.equal(rules.updateAllowed(exe(`${FORGE}v0.3.2/STACKER-Setup-0.3.2.exe`), "win32"), true);
  const dmg = "STACKER-0.3.2-Mac-Apple-silicon.dmg";
  assert.equal(rules.updateAllowed(exe(`${GH}v0.3.2/${dmg}`, dmg), "darwin"), true);
});

test("anything else is refused", () => {
  const good = `${GH}v0.3.2/STACKER-Setup-0.3.2.exe`;
  assert.equal(rules.updateAllowed(exe(good), "darwin"), false);                     // Windows' file on a Mac
  assert.equal(rules.updateAllowed(exe(good), "linux"), false);
  assert.equal(rules.updateAllowed(exe(good, "STACKER-Setup-0.3.2.exe", "abc"), "win32"), false);   // no real SHA-256
  assert.equal(rules.updateAllowed(exe(good, "evil.exe"), "win32"), false);
  assert.equal(rules.updateAllowed(exe("https://github.com/someone/STACKER/releases/download/v0.3.2/STACKER-Setup-0.3.2.exe"), "win32"), false);
  assert.equal(rules.updateAllowed(exe(`http://github.com/MichelePancera/STACKER/releases/download/v0.3.2/STACKER-Setup-0.3.2.exe`), "win32"), false);
  assert.equal(rules.updateAllowed(exe(`${GH}v0.3.2/STACKER-Setup-0.3.2.exe?x=1`), "win32"), false);
  assert.equal(rules.updateAllowed(exe(`${GH}v0.3.2/other/STACKER-Setup-0.3.2.exe`), "win32"), false);
  assert.equal(rules.updateAllowed(exe(`${GH}v0.3.1/STACKER-Setup-0.3.2.exe`), "win32"), false);   // the tag and the name disagree
  assert.equal(rules.updateAllowed(exe(`${GH}v0.3.2/../../x/STACKER-Setup-0.3.2.exe`), "win32"), false);
  assert.equal(rules.updateAllowed(null, "win32"), false);
});

/* A fetch answering `bytes`, in two pieces, as net.fetch would. */
function fakeFetch(bytes, status = 200) {
  return async () => {
    const half = Math.floor(bytes.length / 2);
    const body = new ReadableStream({
      start(controller) {
        controller.enqueue(new Uint8Array(bytes.subarray(0, half)));
        controller.enqueue(new Uint8Array(bytes.subarray(half)));
        controller.close();
      },
    });
    return new Response(status === 200 ? body : null, { status, headers: { "content-length": String(bytes.length) } });
  };
}

test("the download is kept only when its SHA-256 matches", async () => {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "stacker-update-"));
  const bytes = crypto.randomBytes(5000);
  const sha256 = crypto.createHash("sha256").update(bytes).digest("hex");
  const file = path.join(folder, "STACKER-Setup-0.3.2.exe");
  const seen = [];
  await downloadChecked({ url: "u", sha256, file, fetchImpl: fakeFetch(bytes), onProgress: (done, total) => seen.push([done, total]) });
  assert.deepEqual(fs.readFileSync(file), bytes);
  assert.deepEqual(seen.at(-1), [5000, 5000]);
  assert.equal(fs.existsSync(`${file}.part`), false);

  const other = path.join(folder, "STACKER-Setup-0.3.3.exe");
  await assert.rejects(downloadChecked({ url: "u", sha256: SHA, file: other, fetchImpl: fakeFetch(bytes) }), /SHA-256 differs/);
  assert.equal(fs.existsSync(other), false);
  assert.equal(fs.existsSync(`${other}.part`), false);

  await assert.rejects(downloadChecked({ url: "u", sha256, file: other, fetchImpl: fakeFetch(bytes, 404) }), /404/);
  fs.rmSync(folder, { recursive: true, force: true });
});

test("Windows' installer runs silently over this copy and opens the app after", () => {
  assert.deepEqual(windowsInstallCommand("C:\\t\\STACKER-Setup-0.3.2.exe"),
    { command: "C:\\t\\STACKER-Setup-0.3.2.exe", args: ["/S", "--updated", "--force-run"] });
});
