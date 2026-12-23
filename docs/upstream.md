# Upstream

readerly ports [mozilla/readability](https://github.com/mozilla/readability),
version **0.6.0** as published on npm (`@mozilla/readability@0.6.0`).

`main` upstream still says `0.6.0` in its `package.json` but is ahead of that
release. Up to commit `ab4027a` (2026-07-09) it changes:

- `_getArticleTitle`: also splits titles on en and em dashes, and on any
  whitespace around the separator.
- `_grabArticle`: collects consecutive phrasing content in a fragment and trims
  its whitespace at both ends before wrapping it in a paragraph.
- `okMaybeItsACandidate`: adds `mathjax`.
- `videos`: adds bilibili.

Its `test/test-pages` may expect that newer behaviour, so take the pages and the
code from the same revision.

The reference for the parity tests is that npm release, pinned in
`tests/parity/package.json` and run on jsdom by `tests/parity/readability.mjs`.

## Where each part is

- `src/readerly/_readability.py`: `Readability.js`, with the same function names in
  the same order. The comments that start with "JS:" explain where a literal
  translation would do something else in Python.
- `src/readerly/_readerable.py`: `Readability-readerable.js`.
- `src/readerly/_dom.py`: the part of the DOM that they use, with its own names.
- `src/readerly/_parser.py`: HTML to that DOM. lxml parses it, and the differences
  with an HTML5 parser that matter for an article are put right.
- `src/readerly/_url.py` and `_css.py`: `new URL()` and `element.style`.

## Known differences

- With badly broken HTML (closing tags missing, elements wrongly nested) libxml2
  builds another tree than a browser, and the article can change. In 202 pages taken
  as servers send them, 186 give the same result, and the text of the others is
  almost the same (see `bench/README.md`).
- When a page is read again to try with other options, Readability.js parses its own
  HTML; readerly copies the nodes. They differ if a `<p>` ended up inside another.
- jsdom, which runs the reference, takes `<o:p>` for a `<p>` in
  `querySelectorAll("p")`. Browsers do not, and neither does readerly.
- An attribute without a value, such as `nowrap`, gets its own name as the value if
  the page also writes it like that somewhere.
- The libxml2 inside lxml depends on the platform: 2.14 in lxml 6 for Linux and
  macOS, 2.11 for Windows. The old ones decode the entities inside an `<iframe>` and
  lose attributes with an invalid name.
