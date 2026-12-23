# Changelog

The format is the one of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
versions follow [Semantic Versioning](https://semver.org).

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
