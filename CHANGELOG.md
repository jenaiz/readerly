# Changelog

The format is the one of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
versions follow [Semantic Versioning](https://semver.org).

## 0.4.0 - 2026-12-26

By default the result is still the one of Readability.js.

### Changed

- `use_whole_page` does again only what it did in 0.3.0: if the page is not an article, or
  what was found are its menus, you get the page without its menus. It does not change
  articles any more. What it did to them since 0.3.1 is now in `tidy_article`.

  **To get the same results as in 0.3.3, add `tidy_article=True`** where you have
  `use_whole_page=True`.

### Added

- The option `tidy_article`. It finds all the text of a short article that is split in
  boxes, and leaves out what is around an article: the links to other pages after a short
  one, the links to skip a part of the page, the breadcrumbs, the boxes of breaking news
  and what is left after the text.

## 0.3.3 - 2026-12-26

By default the result is still the one of Readability.js.

### Fixed

- `use_whole_page` removed parts of some articles, most of them since 0.3.2, because of
  their name or shape. These stay now:
    - an article in a box with a name such as "has-breadcrumbs";
    - lines that are repeated, as in the chorus of a song, a list of exercises or a log;
    - at the end, a list of headings such as a programme, a heading that is a sentence, a
      section about copyright, the credit of an image and a list of links without images;
    - the only paragraph of a short page, such as that of a video, if it has breadcrumbs;
    - the links to documents of a short article, and its video if there is a menu in it;
    - a list of links that is all there is in the page, such as the dishes of a
      restaurant. The result was `None`.
- `use_whole_page` finds all the text of a short article whose paragraphs are in several
  boxes of the same kind, as in the short news of spiegel.de. Readability.js takes the box
  with the highest score, and leaves out the ones next to it if theirs is low.
- `skip_repeated_images` took some different images for copies: those told apart by a
  parameter such as `q=` or `h=` that is not a size, by a number such as "w10", or, without
  a description, by their proportions.

## 0.3.2 - 2026-12-26

By default the result is still the one of Readability.js.

### Fixed

- `use_whole_page` leaves out more of what is around an article and not in it:
    - the breadcrumbs, such as "Home > Sport > Tennis";
    - the boxes of breaking news that repeat a line to move it across the screen. In a
      short page, that box could be all that was found;
    - at the end, the copyright of the site, a box with the titles of other pages,
      headings with nothing below them and horizontal rules.
- `use_whole_page` could return a few links of a menu, if the page had no article and the
  menu was not marked as such.

## 0.3.1 - 2026-12-25

By default the result is still the one of Readability.js.

### Fixed

- `use_whole_page` could return a short article with a box of links to other pages after
  it. When Readability.js finds less than 500 characters, it tries again with fewer
  filters, and the box is what made it long enough. Now you get the article alone.
- `use_whole_page` leaves out the links to skip a part of the page, such as "Skip to
  content", also when there are no menus in the article. It knows more of them.

## 0.3.0 - 2026-12-23

By default the result is still the one of Readability.js.

### Added

- The option `skip_repeated_images`: of the copies of an image for several screens, it
  keeps the largest.

### Fixed

- `use_whole_page` did nothing when Readability.js took all of a page with its menus for
  the article, because the menus made it long. It happens in short pages, such as those of
  a video. Now you get the page without its menus, or `None` if there is nothing else.
- `use_whole_page` could remove all of the page because of a long list of links in it.

## 0.2.0 - 2026-12-23

The code is the same as in 0.1.0.

### Changed

- The versions are published from GitHub Actions, with PyPI's Trusted Publishing.

## 0.1.0 - 2026-12-23

The first version.

### Added

- `Readability`, a port of Readability.js 0.6.0, with all its options.
- `is_probably_readerable`, to know if a page looks like an article.
- Options that Readability.js does not have, off by default: `use_whole_page`,
  `find_lazy_images`, `unwrap_headings` and `skip_junk_images`.
- `to_markdown`, to turn the article into Markdown.
