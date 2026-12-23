// The reference for the parity tests: Readability.js on jsdom.
// stdin: JSON array of {html, url}.
// stdout: JSON array of {article, readerable, seconds}, in the same order, or of
// {error} where jsdom or Readability.js fail.
import { readFileSync } from "node:fs";
import { JSDOM, VirtualConsole } from "jsdom";
import { Readability, isProbablyReaderable } from "@mozilla/readability";

const quiet = new VirtualConsole();
const results = JSON.parse(readFileSync(0, "utf8")).map(({ html, url }) => {
  let window;
  try {
    const started = performance.now();
    window = new JSDOM(html, { url, virtualConsole: quiet }).window;
    // parse() modifies the document, so this has to go first.
    const readerable = isProbablyReaderable(window.document);
    const article = new Readability(window.document).parse();
    return { article, readerable, seconds: (performance.now() - started) / 1000 };
  } catch (error) {
    return { error: String(error) };
  } finally {
    window?.close();
  }
});
process.stdout.write(JSON.stringify(results));
