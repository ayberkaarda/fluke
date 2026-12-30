/**
 * Offers a built site as GitHub Pages does: below /fluke/, and with 404.html, if there is one, at
 * unknown addresses.
 */
import { existsSync, readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, resolve, sep } from "node:path";

const [folder = "dist", port = "4286"] = process.argv.slice(2);
const root = resolve(folder);
const lost = resolve(root, "404.html");
const TYPES: Readonly<Record<string, string>> = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".txt": "text/plain; charset=utf-8",
  ".woff2": "font/woff2",
};

createServer((request, response) => {
  const { pathname } = new URL(request.url ?? "/", "http://site");
  const wanted = resolve(root, `.${pathname.replace(/^\/fluke\//, "/").replace(/\/$/, "/index.html")}`);
  const found =
    pathname.startsWith("/fluke/") && wanted.startsWith(root + sep) && existsSync(wanted) && statSync(wanted).isFile();
  const file = found ? wanted : lost;
  if (!existsSync(file)) return response.writeHead(404).end();
  response.writeHead(found ? 200 : 404, { "content-type": TYPES[extname(file)] ?? "application/octet-stream" });
  response.end(readFileSync(file));
}).listen(Number(port), "127.0.0.1");
