# Reader extractor benchmark

Compares extractors of the main content of a web page: readability-lxml,
trafilatura, Mozilla Readability.js, Defuddle and readability-python.

Corpora (download them, never commit them):

- Zyte: `git clone https://github.com/scrapinghub/article-extraction-benchmark`
  (181 news pages, `ground-truth.json` with the article text).
- WebMainBench: `webmainbench.jsonl` from huggingface.co/datasets/opendatalab/WebMainBench
  (7,809 pages, human-annotated `main_html`); `build_webmainbench.py` samples it.

A corpus folder holds `html/<key>.html[.gz]`, `urls.json` and `truth.json`
(and `truth_struct.json`, `meta.json` for WebMainBench).

    python run_py.py CORPUS OUT                 # readability-lxml, trafilatura
    npm install && node run_js.mjs CORPUS OUT    # Readability.js, Defuddle
    node run_js.mjs CORPUS OUT defuddle 0 100    # Defuddle leaks: slices
    python describe_js.py OUT
    python run_readability_python.py CORPUS OUT  # own venv: same module name
    python run_readerly.py CORPUS OUT            # with the project's venv
    python evaluate.py CORPUS OUT

Two more scripts look at how close readerly is to Readability.js:

    python parity.py CORPUS [PROCESSES]          # needs the packages of tests/parity
    python fetch_raw.py CORPUS OUT_CORPUS [N]    # pages as servers send them

Text is scored with Zyte's metric (4-word shingles); headings and images
against the annotated content when there is one.

Results, 2026-12-23 (F1 on article pages; images kept):

| | Zyte (181) | WebMainBench (554 of 1000) | images (WMB) |
|---|---|---|---|
| readerly | 0.958 | 0.855 | 79 % |
| Readability.js 0.6.0 | 0.952 | 0.855 | 79 % |
| Defuddle 0.19.13 | — | 0.826 | 67 % |
| readability-python 0.5.0 | 0.889* | 0.800 | 0 % |
| readability-lxml 0.8.1 | 0.914 | 0.759 | 49 % |
| trafilatura 2.0.0 | 0.950* | 0.753 | 42 % |

\* all pages of the corpus.

readerly is ahead in Zyte only because jsdom fails on one of its pages; in the other
180 the results are the same.

Pages where readerly gives exactly the result of Readability.js, field by field:

| corpus | same result | ms per page: readerly | Readability.js on jsdom |
|---|---|---|---|
| Zyte | 180 of 180 | 31 | 145 |
| WebMainBench | 996 of 1000 | 35 | 236 |
| 202 pages as servers send them | 186 of 202 | 45 | 171 |

The times are from one laptop with other work running. WebMainBench has HTML that a
browser wrote back; the last row has the source of 202 of its pages. In the 16 that
differ there, the text is almost the same: the F1 of its words is 0.97 or more.
