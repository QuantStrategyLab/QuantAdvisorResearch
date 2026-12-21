"""Marks the Chinese passages that older published reports still contain."""

from __future__ import annotations

import html
import re

# Reports published before 2026-12-19 can carry Chinese text; the archive keeps it unchanged.
_CJK_TEXT = re.compile(r"[\u4e00-\u9fff]")


def archived_text(value: str) -> str:
    """Escaped report text, marked with its language when it is Chinese."""
    text = html.escape(value)
    return f'<span lang="zh">{text}</span>' if _CJK_TEXT.search(value) else text


def original_language_note(content_html: str) -> str:
    if not _CJK_TEXT.search(content_html):
        return ""
    return (
        '<div class="notice" role="note"><p>'
        "Some passages in this report are in Chinese. They are kept as they were published."
        "</p></div>"
    )
