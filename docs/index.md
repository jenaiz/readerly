# readerly

readerly extracts the main content of a web page. It is a Python port of Mozilla's
[Readability.js](https://github.com/mozilla/readability), the library behind the reader
view of Firefox, and returns the same as version 0.6.0.

```python
from readerly import Readability

article = Readability(html, "https://example.com/news/page.html").parse()
if article is not None:
    print(article.title)
    print(article.content)
```

!!! warning "Sanitize the result before showing it"

    Like Readability.js, readerly removes scripts, but not everything that can run code
    in a browser.

- [Guide](guide.md): from a page to an article, step by step.
- [Reference](reference.md): every function, option and field.
- [Following upstream](upstream.md): the differences with Readability.js, and how to port
  its new versions.
- [Benchmark](https://github.com/jenaiz/readerly/blob/main/bench/README.md): how it
  compares with others.
