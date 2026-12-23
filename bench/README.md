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
    python evaluate.py CORPUS OUT

Text is scored with Zyte's metric (4-word shingles); headings and images
against the annotated content when there is one.

Results, 2026-12-23 (F1 on article pages; images kept):

| | Zyte (181) | WebMainBench (554 of 1000) | images (WMB) |
|---|---|---|---|
| Readability.js 0.6.0 | 0.952 | 0.855 | 79 % |
| Defuddle 0.19.13 | — | 0.826 | 67 % |
| readability-python 0.5.0 | 0.889* | 0.800 | 0 % |
| readability-lxml 0.8.1 | 0.914 | 0.759 | 49 % |
| trafilatura 2.0.0 | 0.950* | 0.753 | 42 % |

\* all pages of the corpus.
