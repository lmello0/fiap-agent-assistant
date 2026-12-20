"""Text helpers: decoding, slugs, HTML/transcript cleanup."""

from __future__ import annotations

import html
import re
import unicodedata


def decode_bytes(data: bytes) -> str:
    """Decode a response body.

    Parts of the FIAP platform serve ISO-8859-1/cp1252 bytes while declaring
    UTF-8, so a strict UTF-8 decode is tried first and cp1252 is the fallback.
    """
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def slugify(value: str, max_len: int = 60) -> str:
    value = unicodedata.normalize("NFKD", html.unescape(value))
    value = value.encode("ascii", "ignore").decode("ascii").lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value[:max_len].rstrip("-") or "item"


def squash(value: str) -> str:
    """Collapse whitespace (including &nbsp;) into single spaces."""
    return re.sub(r"\s+", " ", html.unescape(value).replace("\xa0", " ")).strip()


_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<\s*(br|/div|/p|/li)\s*/?\s*>", re.I)
_TS = re.compile(r"\[(\d{2}:\d{2}:\d{2})\]")


def html_to_text(value: str) -> str:
    value = _BREAK.sub("\n", value)
    value = html.unescape(_TAG.sub("", value)).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in value.splitlines()]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def clean_transcript(value: str) -> str:
    """Turn the platform's HTML-ish transcript into one paragraph per timestamp."""
    text = html_to_text(value)
    # Guarantee each [hh:mm:ss] marker starts a new paragraph.
    text = _TS.sub(lambda m: f"\n\n[{m.group(1)}]", text)
    paras = [re.sub(r"\s+", " ", p).strip() for p in text.split("\n\n")]
    return "\n\n".join(p for p in paras if p)


def fmt_duration(seconds: int | float | str | None) -> str:
    try:
        s = int(float(seconds or 0))
    except (TypeError, ValueError):
        return "?"
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m{s:02d}s"
