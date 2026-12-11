"""The few formatting marks a message may use (docs/plan/07-registration-and-messages.md §5, 11 Dec 2026).

Staff write messages in a plain text box with a small toolbar. The toolbar writes these marks, and the email (and the
bell, web/lib/rich-text.tsx) shows them as formatting:

    **bold**    *italic*    [words](https://… or /portal/page/)
    - a bullet (also "* " or "• ")    1. a numbered item (also "1) ")

Every line is a paragraph, as before. Anything else is shown exactly as typed: the text is escaped before any mark is
read, so a message can never carry its own HTML, and links go only to http(s), mailto or a page of the portal.
"""

import re
from html import escape

LINK = re.compile(r"\[([^\[\]\n]{1,200})\]\(([^()\s]{1,500})\)")
BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
ITALIC = re.compile(r"(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*\w])")
BULLET = re.compile(r"^(?:[-*•])\s+(.*)$")
NUMBERED = re.compile(r"^(\d{1,3})[.)]\s+(.*)$")

ORANGE = "#bf4a0e"


def safe_url(url: str, base_url: str | None) -> str | None:
    """Only web, mail and portal links; a portal path becomes a full address."""
    if url.startswith(("https://", "http://", "mailto:")):
        return url
    if url.startswith("/") and not url.startswith("//"):
        return f"{(base_url or '').rstrip('/')}{url}"
    return None


def _marks(escaped: str) -> str:
    escaped = BOLD.sub(r"<strong>\1</strong>", escaped)
    return ITALIC.sub(r"<em>\1</em>", escaped)


def inline_html(text: str, base_url: str | None) -> str:
    out: list[str] = []
    last = 0
    for match in LINK.finditer(text):
        out.append(_marks(escape(text[last : match.start()])))
        url = safe_url(match.group(2), base_url)
        words = _marks(escape(match.group(1)))
        out.append(f"<a href='{escape(url)}' style='color:{ORANGE}'>{words}</a>" if url else escape(match.group(0)))
        last = match.end()
    out.append(_marks(escape(text[last:])))
    return "".join(out)


def inline_text(text: str, base_url: str | None) -> str:
    def link(match: re.Match[str]) -> str:
        url = safe_url(match.group(2), base_url)
        return f"{match.group(1)} ({url})" if url else match.group(0)

    text = LINK.sub(link, text)
    text = BOLD.sub(r"\1", text)
    return ITALIC.sub(r"\1", text)


def blocks(body: str) -> list[tuple[str, list[str]]]:
    """[("p", [line]) | ("ul", [items]) | ("ol", [items])], each line of the message once."""
    out: list[tuple[str, list[str]]] = []
    for raw in body.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        bullet, numbered = BULLET.match(line), NUMBERED.match(line)
        kind, item = ("ul", bullet.group(1)) if bullet else ("ol", numbered.group(2)) if numbered else ("p", line)
        if kind != "p" and out and out[-1][0] == kind:
            out[-1][1].append(item)
        else:
            out.append((kind, [item]))
    return out


def to_html(body: str, base_url: str | None = None) -> str:
    parts: list[str] = []
    for kind, lines in blocks(body):
        if kind == "p":
            parts.append(f"<p style='margin:0 0 12px;line-height:1.55'>{inline_html(lines[0], base_url)}</p>")
        else:
            items = "".join(f"<li style='margin:0 0 4px;line-height:1.55'>{inline_html(item, base_url)}</li>" for item in lines)
            parts.append(f"<{kind} style='margin:0 0 12px;padding-left:22px'>{items}</{kind}>")
    return "".join(parts)


def to_text(body: str, base_url: str | None = None) -> list[str]:
    """The plain-text part: one entry per paragraph or list."""
    parts: list[str] = []
    for kind, lines in blocks(body):
        if kind == "p":
            parts.append(inline_text(lines[0], base_url))
        elif kind == "ul":
            parts.append("\n".join(f"• {inline_text(item, base_url)}" for item in lines))
        else:
            parts.append("\n".join(f"{n}. {inline_text(item, base_url)}" for n, item in enumerate(lines, 1)))
    return parts
