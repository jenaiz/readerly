# Changelog

The format is the one of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
versions follow [Semantic Versioning](https://semver.org).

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
