"""Python port of Mozilla's Readability.js."""

from importlib.metadata import version

from readerly._markdown import to_markdown
from readerly._readability import Article, Readability
from readerly._readerable import is_probably_readerable

__all__ = [
    "Article",
    "Readability",
    "__version__",
    "is_probably_readerable",
    "to_markdown",
]

__version__ = version("readerly")
