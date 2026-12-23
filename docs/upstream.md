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
