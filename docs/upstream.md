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
- `src/readerly/_improvements.py` and `_markdown.py`: what upstream does not have. In
  `_readability.py` it is only called where an option is on.

## Following upstream

`.github/workflows/upstream.yml` looks every Monday for a new release on npm. If there
is one the job fails, and goes on failing each week until it is ported. Its log has the
diff of the code and the test pages where the result is not the same any more. The
workflow can only read, so it does not open an issue. GitHub turns off the scheduled
workflows of a public repo after 60 days without activity: they have to be turned on
again in the Actions tab.

The same check, by hand:

    python tests/parity/check_upstream.py          # against the pinned version
    python tests/parity/check_upstream.py 0.5.0    # against another one

### How to port a new version

1. Read the diff. Its headers name the function that each part belongs to, and that
   function has the same name here.
2. Move the pin to the new version, X:
   - `npm install --ignore-scripts --save-exact @mozilla/readability@X` in
     `tests/parity`, which updates `package.json` and `package-lock.json`.
   - The commit of the tag X, and the version, in `tests/conformance/fetch.py`
     (`git ls-remote https://github.com/mozilla/readability "refs/tags/X*"`; if there
     are two lines, the one that ends in `^{}`).
   - The version in the headers of `_readability.py` and `_readerable.py`, and here.
   - The version in `bench/package.json`.
3. Get the new pages with `python tests/conformance/fetch.py`, and put their number in
   `test_conformance.py`.
4. Run `uv run pytest`. The conformance and parity tests that fail are what is left to
   port.
5. Apply the diff in order, function by function, without improving anything on the
   way. Look out for what is not the same in Python; the comments with "JS:" show how
   it was solved before:
   - regular expressions: `\s`, `\w`, `\d`, `\b` and `$`;
   - lengths, which count UTF-16 code units;
   - what is true or false: empty lists and objects are true;
   - divisions by zero, and recursive functions;
   - lists that change while they are read, such as `children`.
   If the new code uses a part of the DOM that is missing, add it to `_dom.py` with
   the name it has there.
6. Add a test to `tests/test_functions.py` for each function whose result changes.
7. Run the benchmark and `bench/parity.py` (see `bench/README.md`) and update the
   tables. readerly has to give what the new version gives, also where that is worse.
8. Review the lists of this page: what `main` has ahead of the release, and the known
   differences.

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
- libxml2 drops what is nested deeper than 2048 elements.
- The libxml2 inside lxml depends on the platform: 2.14 in lxml 6 for Linux and
  macOS, 2.11 for Windows. The old ones decode the entities inside an `<iframe>` and
  lose attributes with an invalid name.
