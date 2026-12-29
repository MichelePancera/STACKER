/*
 * Vite: builds the web app and serves it while you work on it.
 *
 * - /api and /stackjs (the preview's interactive parts) go to the app's server
 *   (webapp/server, `python -m uvicorn ...`, README).
 *   WEBAPP_API changes where (the browser tests point it at the stand-in server).
 * - /mathjax serves MathJax 2.7.9 from node_modules: the version STACK's scripts
 *   call, self-hosted rather than from a public CDN (tech plan 8.1, point 5). Its
 *   files carry Access-Control-Allow-Origin: * because the student preview runs in a
 *   sandboxed frame with no origin of its own, and MathJax's fonts are fetched with
 *   CORS. They are a public library: nothing private is opened up.
 */
import react from "@vitejs/plugin-react";
import { cpSync, createReadStream, existsSync, realpathSync, statSync } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import path from "node:path";
import { defineConfig, type Plugin } from "vite";

const MATHJAX_ROOT = path.resolve(import.meta.dirname, "node_modules/mathjax");
// Only what the preview's configuration (TeX-MML-AM_CHTML) loads: the other configurations and Internet Explorer's speech rules were 9 MB of 15.
const MATHJAX_PARTS = ["MathJax.js", "config/TeX-MML-AM_CHTML.js", "extensions", "jax/input", "jax/output/CommonHTML", "jax/element", "localization/en", "fonts/HTML-CSS/TeX/woff"];
const TYPES: Record<string, string> = { ".js": "text/javascript", ".woff": "font/woff", ".otf": "font/otf", ".json": "application/json", ".css": "text/css" };

function selfHostedMathJax(): Plugin {
  const serve = (req: IncomingMessage, res: ServerResponse, next: () => void) => {
    const rel = decodeURIComponent((req.url ?? "/").split("?")[0]).replace(/^\/+/, "");
    const file = path.resolve(MATHJAX_ROOT, rel);
    if (!file.startsWith(MATHJAX_ROOT + path.sep) || !existsSync(file) || !statSync(file).isFile()) return next();
    res.setHeader("Content-Type", TYPES[path.extname(file)] ?? "application/octet-stream");
    res.setHeader("Access-Control-Allow-Origin", "*");
    res.setHeader("Cache-Control", "public, max-age=86400");
    createReadStream(file).pipe(res);
  };
  return {
    name: "self-hosted-mathjax",
    configureServer: (server) => { server.middlewares.use("/mathjax", serve); },
    configurePreviewServer: (server) => { server.middlewares.use("/mathjax", serve); },
    writeBundle: (options) => {
      const out = path.resolve(options.dir ?? "dist", "mathjax");
      for (const part of MATHJAX_PARTS) cpSync(path.join(MATHJAX_ROOT, part), path.join(out, part), { recursive: true, filter: (file) => !file.endsWith("mathmaps_ie.js") });
    },
  };
}

const api = process.env.WEBAPP_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), selfHostedMathJax()],
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy: { "/api": api, "/stackjs": api, "/help": api },
    // In a second checkout node_modules may be a link to the first one's: its fonts are served from where they really are.
    fs: { allow: [import.meta.dirname, realpathSync(path.resolve(import.meta.dirname, "node_modules"))] } },
  preview: { host: "127.0.0.1", port: 4173, strictPort: true, proxy: { "/api": api, "/stackjs": api, "/help": api } },
});
