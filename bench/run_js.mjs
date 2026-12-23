// Run Readability.js and Defuddle: node run_js.mjs CORPUS_DIR OUT_DIR [NAME START END]
// Writes the raw HTML they return; describe_js.py turns it into the same stats.
// Defuddle leaks memory over a long run: give it a slice of pages per process
// (NAME START END); each slice is written as NAME.partSTART.raw.json.
import fs from "fs";
import zlib from "zlib";
import path from "path";
import { JSDOM, VirtualConsole } from "jsdom";
import { Readability } from "@mozilla/readability";
const { Defuddle } = await import("defuddle/node");

const [corpus, out, only, start, end] = process.argv.slice(2);
const urls = JSON.parse(fs.readFileSync(path.join(corpus, "urls.json"), "utf8"));
const files = fs.readdirSync(path.join(corpus, "html"));
const quiet = new VirtualConsole();
// Each page gets its own window, closed afterwards or jsdom runs out of memory.
async function withDocument(html, url, fn) {
  const { window } = new JSDOM(html, { url, virtualConsole: quiet });
  try { return await fn(window.document); } finally { window.close(); }
}
const run = {
  readability_js: (html, url) => withDocument(html, url, (doc) => new Readability(doc).parse()?.content),
  defuddle: (html, url) => withDocument(html, url, async (doc) => (await Defuddle(doc, url, { markdown: false })).content),
};
fs.mkdirSync(out, { recursive: true });
const pages = Object.entries(urls).slice(Number(start ?? 0), end ? Number(end) : undefined);
for (const [name, fn] of Object.entries(run)) {
  if (only && name !== only) continue;
  const result = {}; const started = Date.now();
  for (const [key, url] of pages) {
    const file = files.find((f) => f.startsWith(key + ".html"));
    let raw = fs.readFileSync(path.join(corpus, "html", file));
    if (file.endsWith(".gz")) raw = zlib.gunzipSync(raw);
    try { result[key] = (await fn(raw.toString("utf8"), url)) || ""; }
    catch (e) { result[key] = ""; }
  }
  result._seconds = (Date.now() - started) / 1000;
  const file = only ? `${name}.part${start}.raw.json` : `${name}.raw.json`;
  fs.writeFileSync(path.join(out, file), JSON.stringify(result));
  console.log(name, result._seconds, "s");
}
