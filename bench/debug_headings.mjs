// Why does Readability.js drop headings? node debug_headings.mjs PAGE URL
import fs from "fs";
import { JSDOM, VirtualConsole } from "jsdom";
import { Readability } from "@mozilla/readability";
const [file, url] = process.argv.slice(2);
const logs = [];
const orig = console.log;
console.log = (...a) => logs.push(a.map((x) => (x && x.outerHTML ? x.outerHTML.slice(0, 90) : String(x))).join(" "));
new Readability(new JSDOM(fs.readFileSync(file, "utf8"), { url, virtualConsole: new VirtualConsole() }).window.document, { debug: true }).parse();
console.log = orig;
for (const l of logs) if (/mw-heading|<h2/.test(l)) console.log(l.slice(0, 200));
