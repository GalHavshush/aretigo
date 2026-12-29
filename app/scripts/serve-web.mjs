// Serves the web build (`npm run web:build`) at http://localhost:8090, and passes /api on to the API
// on port 8000. One address for both, as on the real host, so the browser needs no CORS.
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer, request } from "node:http";
import { extname, join, sep } from "node:path";
import { fileURLToPath } from "node:url";

const PORT = 8090;
const API_PORT = 8000;
const DIST = fileURLToPath(new URL("../dist", import.meta.url));
const TYPES = {
  ".css": "text/css",
  ".html": "text/html; charset=utf-8",
  ".ico": "image/x-icon",
  ".js": "text/javascript",
  ".json": "application/json",
  ".png": "image/png",
  ".ttf": "font/ttf",
};

if (!existsSync(join(DIST, "index.html"))) {
  console.error("No web build yet. Run `npm run web:build` first.");
  process.exit(1);
}

const passOn = (req, res, path) => {
  const call = request({ port: API_PORT, path, method: req.method, headers: req.headers }, (answer) => {
    res.writeHead(answer.statusCode, answer.headers);
    answer.pipe(res);
  });
  call.on("error", () => res.writeHead(502).end()); // the API is not running
  req.pipe(call);
};

createServer((req, res) => {
  const { pathname, search } = new URL(req.url, "http://localhost");
  if (pathname.startsWith("/api/")) return passOn(req, res, pathname.slice("/api".length) + search);
  const asked = join(DIST, decodeURIComponent(pathname));
  // A path that is not a file is a screen of the app, which finds its own way from index.html.
  const isFile = asked.startsWith(DIST + sep) && existsSync(asked) && statSync(asked).isFile();
  const file = isFile ? asked : join(DIST, "index.html");
  res.writeHead(200, { "content-type": TYPES[extname(file)] ?? "application/octet-stream" });
  createReadStream(file).pipe(res);
}).listen(PORT, "127.0.0.1", () => console.log(`http://localhost:${PORT}`));
