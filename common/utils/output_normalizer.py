"""Add utility function for normalizing various types of input into a string.

This module provides a single function `normalize_to_str` that converts input data
such as strings, bytes, or lists of strings into a formatted string. It includes
options for encoding and joining list elements into a concatenated string.

Functions:
    normalize_to_str: Converts `str`, `bytes`, `list[str]`, or `None` into a single
                      normalized string with optional customization.
"""
from __future__ import annotations


def normalize_to_str(
    raw: str | bytes | list[str] | None,
    joiner: str = "\n",
    encoding: str = "utf-8",
) -> str:
    """Normalize various input types into a properly formatted string.

    This function handles values of type `str`, `bytes`, or a list of strings. If the input
    is `None`, an empty string is returned. Bytes will be decoded into a string, lists will
    be joined into a single string, and all other types will be converted to string.

    :param raw: Input value to normalize. Can be of type `str`, `bytes`, a list of strings,
        or `None`.
    :param joiner: Optional string used to join elements if `raw` is a list. Defaults to
        newline character.
    :param encoding: Optional string specifying the character encoding to use if `raw`
        is of type `bytes`. Defaults to "utf-8".
    :return: A normalized string.
    """
    match raw:
        case None:
            return ""
        case bytes():
            return raw.decode(encoding, errors="ignore")
        case list():
            return joiner.join(str(x) for x in raw)
        case _:
            return str(raw)
