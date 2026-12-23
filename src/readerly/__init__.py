"""Python port of Mozilla's Readability.js."""

from importlib.metadata import version

from readerly._readability import Article, Readability
from readerly._readerable import is_probably_readerable

__all__ = ["Article", "Readability", "__version__", "is_probably_readerable"]

__version__ = version("readerly")
