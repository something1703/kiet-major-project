"""The portal's email template (architecture §8). Every notification and message is rendered here, and the preview that
admins see before sending a message uses the same function, so the preview is exactly what is sent.

Email clients ignore most CSS, so the HTML is a single-column table with inline styles, and there is always a plain-text
part with the same words.
"""

from dataclasses import dataclass
from html import escape

from . import rich as rich_text

NAVY = "#00304c"
ORANGE = "#bf4a0e"
MUTED = "#5b6475"


@dataclass(frozen=True)
class Category:
    label: str
    colour: str
    background: str


ASSESSMENT = Category("Assessment", "#1f5aa6", "#e8f0fb")
APPROVAL = Category("Approval needed", "#9a5b00", "#fff3dc")
ACTION = Category("Action needed", "#b42318", "#fdecea")
RESULTS = Category("Results", "#1e7a46", "#e6f5ec")
MESSAGE = Category("Message", "#6941c6", "#f1ecfd")
MENTORING = Category("Mentoring", "#0e7490", "#e3f6fa")
SUBMISSION = Category("Submission", "#1f5aa6", "#e8f0fb")
UPDATE = Category("Update", MUTED, "#eef1f5")

# The first matching prefix wins; kinds are the notification kinds used across the services.
_CATEGORIES: list[tuple[str, Category]] = [
    ("results.", RESULTS),
    ("rejection", ACTION),
    ("absence", ACTION),
    ("message", MESSAGE),
    ("broadcast", MESSAGE),
    ("change", APPROVAL),
    ("team_request", APPROVAL),
    ("bank.dean_step", APPROVAL),
    ("proposal.review", APPROVAL),
    ("submission.review", APPROVAL),
    ("proposal", SUBMISSION),
    ("submission", SUBMISSION),
    ("outcome", SUBMISSION),
    ("panel.", ASSESSMENT),
    ("phase", ASSESSMENT),
    ("event", ASSESSMENT),
    ("note", MENTORING),
    ("progress", MENTORING),
]


def category(kind: str) -> Category:
    for prefix, cat in _CATEGORIES:
        if kind.startswith(prefix):
            return cat
    return UPDATE


def first_name(full_name: str | None) -> str:
    """'Dr. Jitendra Kumar Seth' -> 'Jitendra'; titles are skipped so the greeting reads naturally."""
    titles = {"dr", "dr.", "mr", "mr.", "ms", "ms.", "mrs", "mrs.", "prof", "prof.", "er", "er."}
    for word in (full_name or "").split():
        if word.lower() not in titles:
            return word
    return ""


def _paragraphs(body: str) -> list[str]:
    return [line.strip() for line in body.replace("\r\n", "\n").split("\n") if line.strip()]


@dataclass(frozen=True)
class Rendered:
    subject: str
    text: str
    html: str


def render(
    *,
    kind: str,
    title: str,
    body: str = "",
    link: str | None = None,
    recipient_name: str | None = None,
    sender_line: str | None = None,
    reason: str = "You get this email because of your role in a KIET project.",
    rich: bool = False,
    base_url: str | None = None,
    reply_to_name: str | None = None,
) -> Rendered:
    """One email in the portal's voice. `link` is a full URL; `sender_line` names who sent a message ("From: ...").

    `rich`: the body may use the message marks (emails/rich.py: bold, italic, lists, links; portal paths are made full
    with `base_url`). `reply_to_name`: replies reach this person (the email carries their Reply-To), so the footer says so
    instead of "do not reply"."""
    cat = category(kind)
    name = first_name(recipient_name)
    greeting = f"Dear {name}," if name else "Hello,"
    paragraphs = rich_text.to_text(body, base_url) if rich else _paragraphs(body)
    replies = (
        f"Reply to this email to reach {reply_to_name}."
        if reply_to_name
        else "Please do not reply to this email; use the portal or contact your project coordinator."
    )

    text_parts = [greeting, title, *paragraphs]
    if sender_line:
        text_parts.append(sender_line)
    if link:
        text_parts.append(f"Open it in KIET Projects: {link}")
    text_parts.append(f"{reason} {replies}")
    text_parts.append("KIET Projects · KIET Group of Institutions, Ghaziabad")
    text = "\n\n".join(text_parts)

    body_html = (
        rich_text.to_html(body, base_url)
        if rich
        else "".join(f"<p style='margin:0 0 12px;line-height:1.55'>{escape(p)}</p>" for p in paragraphs)
    )
    sender_html = f"<p style='margin:0 0 12px;color:{MUTED};font-size:14px'>{escape(sender_line)}</p>" if sender_line else ""
    button = (
        "<table role='presentation' cellpadding='0' cellspacing='0' style='margin:22px 0 6px'><tr>"
        f"<td style='background:{ORANGE};border-radius:999px'>"
        f"<a href='{escape(link)}' style='display:inline-block;padding:11px 22px;color:#ffffff;text-decoration:none;"
        "font-weight:600;font-size:15px'>Open in KIET Projects</a></td></tr></table>"
        if link
        else ""
    )
    html = (
        "<!doctype html><html><body style='margin:0;padding:0;background:#f3f5f8'>"
        "<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='background:#f3f5f8;padding:24px 12px'>"
        "<tr><td align='center'>"
        "<table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
        "style='max-width:580px;background:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e3e7ee;"
        "font-family:Arial,Helvetica,sans-serif;color:#1c2433;font-size:15px'>"
        f"<tr><td style='background:{NAVY};padding:18px 24px'>"
        "<div style='color:#ffffff;font-size:17px;font-weight:700'>KIET Projects</div>"
        "<div style='color:#b9c9da;font-size:13px;margin-top:2px'>KIET Group of Institutions · B.Tech Mini and Major projects</div>"
        "</td></tr>"
        "<tr><td style='padding:24px'>"
        f"<span style='display:inline-block;background:{cat.background};color:{cat.colour};font-size:12px;font-weight:700;"
        f"padding:4px 10px;border-radius:999px;letter-spacing:.3px'>{escape(cat.label)}</span>"
        f"<p style='margin:18px 0 6px'>{escape(greeting)}</p>"
        f"<h1 style='font-size:20px;line-height:1.35;color:{NAVY};margin:0 0 14px'>{escape(title)}</h1>"
        f"{body_html}{sender_html}{button}"
        "</td></tr>"
        f"<tr><td style='padding:16px 24px;background:#f8fafc;border-top:1px solid #e3e7ee;color:{MUTED};font-size:12px;line-height:1.5'>"
        f"{escape(reason)} {escape(replies)}<br>"
        "KIET Projects · KIET Group of Institutions, Ghaziabad"
        "</td></tr></table></td></tr></table></body></html>"
    )
    return Rendered(subject=title, text=text, html=html)
