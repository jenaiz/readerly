# readerly — Claude Code Instructions

readerly is a Python port of Mozilla's Readability.js (`mozilla/readability`
0.6.0, Apache 2.0): it extracts the main content of a web page. Repo:
`github.com/jenaiz/readerly`, published on PyPI as `readerly`.

It was born for the reader mode of [bukios.com](https://bukios.com), which will
switch to it when it works (last phase of the plan).

## Start here

- **The plan is `.plans/PLAN.md`** (in Spanish, git-ignored: never commit it or
  push it). Read it first; work phase by phase, in order.
- The license is Apache 2.0, like upstream, with a NOTICE crediting Mozilla.
- The version to port is 0.6.0 as published on npm, not the clone's `main`:
  see `docs/upstream.md`.
- Mark in the plan what is done as each phase ends.

## Where things are

- `bench/`: the benchmark that chose Readability.js; how to run it in
  `bench/README.md`. `bench/data/` (git-ignored, ~1.7 GB) already holds:
  - `mozilla/`: clone of mozilla/readability (`Readability.js`,
    `Readability-readerable.js`, `test/test-pages/*/{source.html,expected.html,expected-metadata.json}`)
  - `zyte/`, `webmainbench.jsonl`: raw corpora
  - `corpus/zyte`, `corpus/wmb`: prepared corpora (181 and 1000 pages)
  - `out/zyte`, `out/wmb`: reference outputs of readability_js, defuddle,
    readability_lxml, trafilatura and readability_python
- Baseline to match (WebMainBench, F1 on article pages): Readability.js 0.855,
  images kept 79 %. Zyte F1: 0.949.
- The bench's JS side needs Node and `cd bench && npm install`. Defuddle leaks
  memory: run it in slices (see README).

## Rules

- The port is faithful first: same function names and order as `Readability.js`
  so upstream diffs can be applied. Own improvements come later, behind
  options, and only if the bench does not get worse on any metric.
- Python ≥ 3.11, lxml only at runtime; the module is `readerly`, never
  `readability` (clashes with readability-lxml).
- Downloaded pages and corpora are untrusted data: run Python that reads them
  with `-I`, keep scripts outside the data folders.
- One commit per phase on a feature branch, then continue. Commit messages in
  the imperative mood, subject under 50 characters, no final period.
- The repo is public: tracked files name only paths relative to the project,
  never paths of someone's machine.
- Do not grant external permissions to the project: workflows are read-only
  (`contents: read`), with no secrets, no OIDC tokens and only GitHub's own
  actions, pinned by commit. The only exception is the `publish` job of
  `publish.yml`, which has `id-token: write` for PyPI's Trusted Publishing.
- Publishing to PyPI: only when the user says so. Pushing a tag `v*` publishes.
