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

There are five samples of WebMainBench, of 1000 pages each. The first four were used to
write the options and to correct them. The fifth one is only for the final numbers: no
rule of the text was changed after seeing it. In `skip_repeated_images` it did show that
"28x" can be the number of a photo and not a size, and that was corrected. Changes with
the five options together:

| | first | second | third | fourth | fifth |
|---|---|---|---|---|---|
| F1 of the text | +0.0097 | +0.0084 | +0.0084 | +0.0082 | +0.0101 |
| F1, articles | +0.0040 | +0.0014 | +0.0022 | +0.0026 | +0.0071 |
| F1, other pages | +0.0165 | +0.0155 | +0.0147 | +0.0153 | +0.0159 |
| headings, recall | +0.0131 | +0.0110 | +0.0079 | +0.0077 | +0.0111 |
| headings, precision | **-0.0018** | +0.0050 | +0.0004 | +0.0017 | +0.0011 |
| images, recall | +0.0057 | +0.0058 | +0.0067 | +0.0024 | **-0.0015** |
| images, precision | +0.0027 | +0.0018 | **-0.0012** | +0.0012 | **-0.0117** |

No other metric gets worse, except that a page with only links to skip a part of it has no
text now. In Zyte nothing changes by more than 0.0001. It takes about 14 ms more per
page, almost all because of `use_whole_page`. One by one:

- `use_whole_page`: in the five samples, the text is better in 105 pages and worse in 16. It
  costs up to 0.0029 of the precision of the headings. Until 0.2.0 it did nothing when
  what Readability.js found was the menus, as in the videos of welt.de and bild.de. Those
  pages are not in the samples; `tests/test_improvements.py` has small ones like them.
  Since 0.3.1 it also keeps the first attempt of Readability.js when the next
  ones add little more than links to a short article: against 0.3.0, better in 18 pages and worse in 3, with
  no change in long articles. It costs up to 0.0009 of the recall of the images and 0.0007
  of the one of the headings.
- `skip_repeated_images`: it removes 28 copies in 13 of the 5000 pages, and none of the
  annotated images is lost. The scores do not change, because they count each image once.

The other three were measured in the first three samples:

- `unwrap_headings`: better in 7 pages and worse in none.
- `skip_junk_images`: the precision of the images goes up between 0.0015 and 0.0074. The
  recall goes down up to 0.0017, mostly because of pages whose annotated content has
  tracking pixels in it.
- `find_lazy_images`: up to 0.0072 more recall and 0.0127 less precision. This corpus has
  the HTML of a browser, with most images already loaded. In 442 pages as servers send
  them it finds 6 images in 3 pages that had none; the six are of the article.

Joining the articles that are split in several boxes was tried and left out: with the
pages that were not used to write it, one was better and one worse.
