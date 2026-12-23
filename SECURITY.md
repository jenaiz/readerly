# Security

## Reporting a vulnerability

Please do not open a public issue. Use
[Report a vulnerability](https://github.com/jenaiz/readerly/security/advisories/new), in
the Security tab of the repository. Only the maintainers can read it.

Say what happens, with the smallest page that shows it, and the versions of readerly,
lxml and Python. The fixes are made for the latest version only.

## What to expect of readerly

It is made to read pages that nobody has checked. These are vulnerabilities:

- a page that takes much longer than others of its size, or much more memory;
- a page that makes it read files, connect to the network or run code.

**The result is not sanitized**, and that is not a vulnerability. Like Readability.js,
readerly removes scripts, but leaves other things that can run code in a browser, such as
`onclick` attributes or `javascript:` addresses in some places. Before showing the HTML,
or the Markdown turned into HTML, pass it through a sanitizer such as
[nh3](https://github.com/messense/nh3), and use a content security policy.

To limit the time spent on huge pages, use `max_elems_to_parse`.
