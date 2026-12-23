import time

import pytest

from readerly import to_markdown


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("", ""),
        ("<p> </p><div></div>", ""),
        ("<h2>One\n two</h2><p>a</p>b<div>c</div>", "## One two\n\na\n\nb\n\nc"),
        ("<p>a <b> b </b><i>c</i> <del>d</del></p>", "a **b** *c* ~~d~~"),
        ("<p><b><i>a</i></b> <b><strong>b</strong></b></p>", "***a*** **b**"),
        ("<b>a</b><b>b</b>", "**ab**"),
        # Bold with punctuation at the edge and a letter outside is not bold.
        ("<b>a:</b>b <b>c:</b> d", "a:b **c:** d"),
        ("<b>\xa0a\xa0</b>b", "**a**\xa0b"),
        ("<p>a<br><br>b<br></p>", "a\\\nb"),
        ("<h3>a<br>b</h3>", "### a b"),
        ("<p>a<!-- x --><script>b</script></p>", "a"),
        # Text that would be read as Markdown.
        ("<p>*a* _b_ [c] `d` &lt;e&gt; f|g</p>", r"\*a\* \_b\_ \[c\] \`d\` \<e\> f\|g"),
        ("<p>1. a</p><p>- b</p><p># c</p><p>+</p>", "1\\. a\n\n\\- b\n\n\\# c\n\n\\+"),
        ("<p>a<br>- b</p>", "a\\\n\\- b"),
        ("<p>-5 &amp;amp; &amp; 1.5</p>", r"-5 \&amp; & 1.5"),
        # Links and images.
        ('<a href="/a b">c</a>', "[c](/a%20b)"),
        ('<a href="/a(b)">c</a>', "[c](</a(b)>)"),
        ("<a>c</a> <a href=''>d</a>", "c d"),
        ("<a href=x>a<br></a>b", "[a](x)\\\nb"),
        ('<a href=x><img src=y alt="a [b]"></a>', r"[![a \[b\]](y)](x)"),
        ("<img><img srcset='a.png 1x, b.png 2x'>", "![](a.png)"),
        ("<a href=x><div><h2>a</h2><p>b</p></div></a>", "## [a](x)\n\nb"),
        ("<a href=x><ul><li>a</ul></a>", "- a"),
        ("<iframe src=x title=a></iframe>", "[a](x)"),
        ("<video><source src=y></video>", "[y](y)"),
        ("<video></video>", ""),
        # Code.
        ("<p><code>a*b</code> <code>`c`</code><code></code></p>", "`a*b` `` `c` ``"),
        (
            '<pre><code class="language-py">a = 1\n  b</code></pre>',
            "```py\na = 1\n  b\n```",
        ),
        ("<pre>a<br>```</pre><pre></pre>", "````\na\n```\n````"),
        # Lists.
        ("<ul><li>a<li>b<ul><li>c</ul></ul>", "- a\n- b\n  - c"),
        ("<ul><li><p>a</p><p>b</p><li>c</ul>", "- a\n\n  b\n\n- c"),
        ("<ol start=9><li>a<li>b<li></ol>", "9. a\n10. b"),
        ("<ol start=x><li>a</ol>", "1. a"),
        ("<ul>a<p>b</p><b>c</b></ul>", "- a\n- b\n- **c**"),
        ("<dl><dt>a<dd>b</dl>", "a\n\n- b"),
        # Other blocks.
        ("<blockquote><p>a</p><p>b</p></blockquote>", "> a\n>\n> b"),
        ("a<hr>b", "a\n\n---\n\nb"),
        ("<figure><img src=a><figcaption>b</figcaption></figure>", "![](a)\n\nb"),
        # Tables.
        (
            "<table><caption>t</caption><tr><th>a<th>b<tr><td>1|2</table>",
            "t\n\n| a | b |\n| --- | --- |\n| 1\\|2 |  |",
        ),
        (
            "<table><tr><td>a<br>b<td><p>c</p></table>",
            "|  |  |\n| --- | --- |\n| a b | c |",
        ),
        ("<table><tr><td>a<tr><td>b</table>", "a\n\nb"),
        ("<table><tr><td><h2>a</h2><td>b</table>", "## a\n\nb"),
        ("<table><tr><td><td></table>", ""),
    ],
)
def test_to_markdown(html: str, expected: str) -> None:
    assert to_markdown(html) == (f"{expected}\n" if expected else "")


def test_private_characters_of_the_text_are_not_marks() -> None:
    assert to_markdown("<p>\ue000**a\ue001**\ue002</p>") == "\\*\\*a\\*\\*\n"


@pytest.mark.parametrize(
    "html",
    [
        "<div>" * 1500 + "x",
        "<ul><li>" * 500 + "x",
        "<p>" + "<span>" * 1500 + "x",
        "<p>" + "<b>a</b>." * 5000 + "x",
        "<table><tr><td>" * 300 + "x",
        "<blockquote>" * 500 + "x",
    ],
)
def test_hostile_markdown_is_not_slow(html: str) -> None:
    started = time.process_time()
    assert "x" in to_markdown(html)
    assert time.process_time() - started < 5
