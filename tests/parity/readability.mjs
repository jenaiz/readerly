// The reference for the parity tests: Readability.js on jsdom.
// stdin: JSON array of {html, url}.
// stdout: JSON array of {article, readerable}, in the same order.
import { readFileSync } from "node:fs";
import { JSDOM, VirtualConsole } from "jsdom";
import { Readability, isProbablyReaderable } from "@mozilla/readability";

const quiet = new VirtualConsole();
const results = JSON.parse(readFileSync(0, "utf8")).map(({ html, url }) => {
  const { window } = new JSDOM(html, { url, virtualConsole: quiet });
  try {
    // parse() modifies the document, so this has to go first.
    const readerable = isProbablyReaderable(window.document);
    return { article: new Readability(window.document).parse(), readerable };
  } finally {
    window.close();
  }
});
process.stdout.write(JSON.stringify(results));
