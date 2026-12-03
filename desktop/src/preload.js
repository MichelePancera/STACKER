/*
 * What the pages get from the shell, and nothing more: no Node, no Electron.
 * Runs sandboxed, with context isolation, in the window's top page only
 * (never in the student preview's frame).
 *
 * - The app's pages (http://127.0.0.1:<port>) get window.stackDesktop, the
 *   DesktopBridge of webapp/web/src/api.ts: pickFolder, openFolder, openExternal, update, onUpdateProgress.
 * - The shell's starting page (a file) gets window.stackStart: Try again,
 *   open the log folder, show the settings file.
 *
 * main.js checks every request again: who sent it, and what it asks for.
 */

"use strict";

const { contextBridge, ipcRenderer } = require("electron");

if (location.protocol === "http:") {
  contextBridge.exposeInMainWorld("stackDesktop", {
    /* A folder chosen in Windows' own dialog, or null if the person cancelled. */
    pickFolder: (startIn) => ipcRenderer.invoke("desktop:pick-folder", typeof startIn === "string" ? startIn : undefined),
    /* Opens a folder that exists in Explorer. */
    openFolder: (folder) => ipcRenderer.invoke("desktop:open-folder", String(folder)),
    /* Opens an http or https address in the person's browser. */
    openExternal: (url) => ipcRenderer.invoke("desktop:open-external", String(url)),
    /* Downloads, checks and installs a newer version (update.js); the app closes when it's ready. */
    update: (download) => ipcRenderer.invoke("desktop:update", {
      name: String(download && download.name), url: String(download && download.url), sha256: String(download && download.sha256),
    }),
    /* How far the download is: callback({done, total}) in bytes. Returns a function that stops listening. */
    onUpdateProgress: (callback) => {
      const listener = (_event, progress) => callback({ done: Number(progress.done) || 0, total: Number(progress.total) || 0 });
      ipcRenderer.on("desktop:update-progress", listener);
      return () => ipcRenderer.removeListener("desktop:update-progress", listener);
    },
  });
} else if (location.protocol === "file:") {
  contextBridge.exposeInMainWorld("stackStart", {
    retry: () => ipcRenderer.invoke("start:retry"),
    openLogFolder: () => ipcRenderer.invoke("start:open-log-folder"),
    showSettingsFile: () => ipcRenderer.invoke("start:show-settings-file"),
  });
}
