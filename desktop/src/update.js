/*
 * Update: a newer version, downloaded, checked and installed from inside the app (Michele, 2026-12-03: "the
 * option in-app to update when new versions come out").
 *
 * The server names the file and its SHA-256 (webapp/server/update_check.py, from the release's SHA256SUMS.txt);
 * main.js lets the page ask only for a file rules.updateAllowed accepts (a STACKER release file, from STACKER's
 * own release pages). Here it is downloaded to a ".part" file, hashed on the way, and kept only if the hash
 * matches. Then:
 * - Windows: the installer runs silently over this copy once the app and its server have closed, and opens
 *   the app again (electron-builder's NSIS installer: /S silent, --updated, --force-run to start it after).
 * - A Mac: the .dmg is opened in the Finder; the person drags STACKER onto Applications. macOS doesn't let an
 *   app that isn't signed with an Apple account replace itself.
 *
 * Pure enough for desktop/tests/update.test.js: the fetch is passed in.
 */

"use strict";

const crypto = require("crypto");
const fs = require("fs");
const path = require("path");

/* Downloads `url` to `file`, checking its SHA-256; onProgress(done, total) as it goes. Throws on any problem. */
async function downloadChecked({ url, sha256, file, fetchImpl, onProgress = () => undefined }) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const part = `${file}.part`;
  const response = await fetchImpl(url);
  if (!response.ok || !response.body) throw new Error(`the download answered ${response.status}`);
  const total = Number(response.headers.get("content-length")) || 0;
  const hash = crypto.createHash("sha256");
  const out = fs.createWriteStream(part);
  let done = 0;
  let lastShown = -1;
  try {
    const reader = response.body.getReader();
    for (;;) {
      const { done: finished, value } = await reader.read();
      if (finished) break;
      const chunk = Buffer.from(value);
      hash.update(chunk);
      if (!out.write(chunk)) await new Promise((resolve) => out.once("drain", resolve));
      done += chunk.length;
      const percent = total ? Math.floor((done * 100) / total) : -1;
      if (percent !== lastShown) {
        lastShown = percent;
        onProgress(done, total);
      }
    }
    await new Promise((resolve, reject) => out.end((problem) => (problem ? reject(problem) : resolve())));
  } catch (problem) {
    out.destroy();
    fs.rmSync(part, { force: true });
    throw problem;
  }
  const got = hash.digest("hex");
  if (got !== String(sha256).toLowerCase()) {
    fs.rmSync(part, { force: true });
    throw new Error("the downloaded file isn't the one released (its SHA-256 differs), so it wasn't installed");
  }
  fs.rmSync(file, { force: true });
  fs.renameSync(part, file);
  return file;
}

/* Windows: how the downloaded installer runs over this copy, silently, and opens the app after. */
function windowsInstallCommand(file) {
  return { command: file, args: ["/S", "--updated", "--force-run"] };
}

module.exports = { downloadChecked, windowsInstallCommand };
