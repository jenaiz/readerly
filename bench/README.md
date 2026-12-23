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

## Options of readerly

`options.py` compares readerly with and without its own options, metric by metric:

    python build_webmainbench.py webmainbench.jsonl OTHER_SAMPLE 1000 CORPUS...
    python options.py CORPUS unwrap_headings skip_junk_images,use_whole_page

The options were written with one sample of WebMainBench. The second one was used to
check them, and made the rules for images stricter. The third one was only used for
the final numbers: after seeing it one option was dropped, and no rule was changed. Each
has 1000 pages. Changes with the
four options together:

| | first | second | third |
|---|---|---|---|
| F1 of the text | +0.0059 | +0.0037 | +0.0066 |
| F1, articles | +0.0043 | +0.0013 | +0.0023 |
| F1, other pages | +0.0076 | +0.0060 | +0.0107 |
| headings, recall | +0.0117 | +0.0083 | +0.0063 |
| headings, precision | +0.0026 | +0.0030 | **-0.0013** |
| images, recall | +0.0005 | +0.0058 | +0.0067 |
| images, precision | +0.0015 | +0.0014 | **-0.0060** |

No other metric gets worse, and nothing changes in Zyte. It takes 9 ms more per page,
almost all because of `use_whole_page`. One by one, in the three samples:

- `use_whole_page`: the text is better in 29 pages and worse in 4. It costs up to 0.0011
  of the precision of the headings.
- `unwrap_headings`: better in 7 pages and worse in none.
- `skip_junk_images`: the precision of the images goes up between 0.0015 and 0.0074. The
  recall goes down up to 0.0017, mostly because of pages whose annotated content has
  tracking pixels in it.
- `find_lazy_images`: up to 0.0072 more recall and 0.0127 less precision. This corpus has
  the HTML of a browser, with most images already loaded. In 442 pages as servers send
  them it finds 6 images in 3 pages that had none; the six are of the article.

Joining the articles that are split in several boxes was tried and left out: with the
pages that were not used to write it, one was better and one worse.
