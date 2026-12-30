"""Deterministic text extraction for Source files (no LLM, no third-party parser).

Supported (EXTRACTABLE_MEDIA_TYPES): plain text, Markdown, HTML, CSV, JSON.
Other accepted media types are stored fine but yield extraction status UNSUPPORTED.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser

from runtime import config

_BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table", "ul", "ol", "pre", "blockquote", "header", "footer"}
_SKIP = {"script", "style", "head"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP:
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP and self._skip:
            self._skip -= 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
        return "\n".join(ln for ln in lines if ln).strip() + "\n"


def extract(media_type: str, raw: bytes) -> tuple[str | None, str | None]:
    """Return (text, None) on success or (None, failure_code)."""
    if media_type not in config.EXTRACTABLE_MEDIA_TYPES:
        return None, "UNSUPPORTED_MEDIA_TYPE"
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, "ENCODING_UNSUPPORTED"
    try:
        if media_type == "text/html":
            parser = _TextExtractor()
            parser.feed(decoded)
            parser.close()
            text = parser.text()
        elif media_type == "application/json":
            text = json.dumps(json.loads(decoded), ensure_ascii=False, indent=2)
        else:
            text = decoded
    except Exception:
        return None, "PARSE_ERROR"
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return None, "EMPTY_TEXT"
    return text, None
