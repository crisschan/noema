"""YAML frontmatter read/write for Markdown objects (Evidence, Knowledge)."""

from __future__ import annotations

from typing import Any

import yaml

_DELIM = "---\n"


class _Quoted(str):
    """String that must always be emitted double-quoted (timestamps, ids)."""


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(
    _Quoted,
    lambda dumper, data: dumper.represent_scalar("tag:yaml.org,2002:str", str(data), style='"'),
)


def dump_yaml(data: dict[str, Any]) -> str:
    return yaml.dump(
        data, Dumper=_Dumper, sort_keys=False, allow_unicode=True,
        default_flow_style=False, width=10**6,
    )


def _quote_strings(value: Any) -> Any:
    if isinstance(value, str):
        return _Quoted(value)
    if isinstance(value, dict):
        return {k: _quote_strings(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_quote_strings(v) for v in value]
    return value


def dumps(frontmatter: dict[str, Any], body: str) -> bytes:
    """Serialize `---\\n<yaml>---\\n<body>`. Body is normalised to end with one newline."""
    if body and not body.endswith("\n"):
        body += "\n"
    text = _DELIM + dump_yaml(_quote_strings(frontmatter)) + _DELIM + body
    return text.encode("utf-8")


def loads(raw: bytes) -> tuple[dict[str, Any], str]:
    """Parse a Markdown file into (frontmatter, body).

    Raises ValueError when the frontmatter is missing, unparseable or not a mapping.
    """
    text = raw.decode("utf-8")
    if not text.startswith(_DELIM):
        raise ValueError("frontmatter delimiter not found")
    end = text.find("\n" + _DELIM, len(_DELIM))
    if end < 0:
        raise ValueError("frontmatter closing delimiter not found")
    fm_text = text[len(_DELIM):end + 1]
    body = text[end + 1 + len(_DELIM):]
    try:
        fm = yaml.safe_load(fm_text)
    except yaml.YAMLError as exc:
        raise ValueError("frontmatter is not valid YAML") from exc
    if not isinstance(fm, dict):
        raise ValueError("frontmatter is not a mapping")
    return fm, body


def dump_yaml_document(data: dict[str, Any]) -> bytes:
    """Whole-file YAML document (source.yaml)."""
    return dump_yaml(_quote_strings(data)).encode("utf-8")


def load_yaml_document(raw: bytes) -> dict[str, Any]:
    try:
        data = yaml.safe_load(raw.decode("utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        raise ValueError("YAML document is not valid") from exc
    if not isinstance(data, dict):
        raise ValueError("YAML document is not a mapping")
    return data
