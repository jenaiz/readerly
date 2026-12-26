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

There are six samples of WebMainBench, of 1000 pages each. The first five were used to
write the options and to correct them. The sixth one, made for 0.3.2, is only for the
final numbers: no rule was changed after seeing it. Changes with all the options
together, in 0.3.2:

| | first | second | third | fourth | fifth | sixth |
|---|---|---|---|---|---|---|
| F1 of the text | +0.0100 | +0.0087 | +0.0088 | +0.0085 | +0.0097 | +0.0117 |
| F1, articles | +0.0041 | +0.0017 | +0.0024 | +0.0027 | +0.0073 | +0.0072 |
| F1, other pages | +0.0171 | +0.0159 | +0.0153 | +0.0161 | +0.0149 | +0.0191 |
| headings, recall | +0.0117 | +0.0103 | +0.0073 | +0.0074 | +0.0108 | +0.0041 |
| headings, precision | +0.0039 | +0.0116 | +0.0087 | +0.0101 | +0.0065 | +0.0071 |
| images, recall | +0.0057 | +0.0058 | +0.0067 | +0.0024 | **-0.0015** | +0.0232 |
| images, precision | +0.0043 | +0.0020 | **-0.0002** | +0.0016 | **-0.0110** | +0.0095 |

No other metric gets worse, except that a page with only links to skip a part of it has no
text now. It takes about 16 ms more per page, almost all because of `use_whole_page`. One
by one:

- `use_whole_page` and `tidy_article`: until 0.3.3 they were one option, `use_whole_page`,
  and both together give the same as it did. Each one alone, against no options, in the six
  samples and Zyte (6181 pages):

  | | pages that change | text better | worse | sum of F1 |
  |---|---|---|---|---|
  | `use_whole_page` | 124 | 101 | 15 | +51.53 |
  | `tidy_article` | 312 | 128 | 19 | +7.03 |
  | both | 416 | 219 | 31 | +58.53 |

  `tidy_article` loses 15 of the headings of the articles, and takes out 158 that are not
  of them. What follows is the history of the old option.
- The old `use_whole_page`: in 0.3.1, in the first five samples, the text was better in 105 pages
  and worse in 16. Until 0.2.0 it did nothing when
  what Readability.js found was the menus, as in the videos of welt.de and bild.de. Those
  pages are not in the samples; `tests/test_improvements.py` has small ones like them.
  Since 0.3.1 it also keeps the first attempt of Readability.js when the next
  ones add little more than links to a short article: against 0.3.0, better in 18 pages and worse in 3, with
  no change in long articles. It costs up to 0.0009 of the recall of the images and 0.0007
  of the one of the headings.
  Since 0.3.2 it also leaves out the breadcrumbs, the boxes of breaking news and what is
  left after the text. Against 0.3.1, in the six samples, the text is better in 105 pages
  and worse in 23, and the precision of the headings goes up between 0.0054 and 0.0092. It
  costs up to 0.0014 of the recall of the headings. In the fifth sample the F1 of the text
  goes down by 0.0004. Most of the pages that lose do it because the breadcrumbs were the
  only place with the title.
  Since 0.3.3 it removes less: a review found that some rules of 0.3.2 also removed parts
  of articles with the same names or shapes, such as a chorus or a programme. It also joins
  the boxes of text of a short article. Against 0.3.2, in the six samples and Zyte, the
  text is better in 13 pages and worse in 18, and the sum of F1 does not change. The price
  is 61 more headings that are not of the article. Pages like those it was corrected for
  are almost not in the samples, so `tests/test_improvements.py` has small ones: a rule
  that is good for these numbers can still be bad for them.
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
