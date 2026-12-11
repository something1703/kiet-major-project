import type { ReactNode } from "react";

/**
 * The few formatting marks a staff message may use, shown the way the email shows them (server/app/emails/rich.py):
 * **bold**, *italic*, [words](https://… or /portal/page/), "- " bullets and "1. " numbered items; every line is a
 * paragraph. Anything else is shown exactly as typed. React escapes the text, and links go only to http(s), mailto or a
 * portal page.
 */

const LINK = /\[([^[\]\n]{1,200})\]\(([^()\s]{1,500})\)/g;
const BOLD = /\*\*(?=\S)(.+?)(?<=\S)\*\*/g;
const ITALIC = /(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*\w])/g;
const BULLET = /^[-*•]\s+(.*)$/;
const NUMBERED = /^(\d{1,3})[.)]\s+(.*)$/;

type Block = { kind: "p" | "ul" | "ol"; lines: string[] };

export function safeUrl(url: string): string | null {
  if (/^(https?:\/\/|mailto:)/.test(url)) return url;
  if (url.startsWith("/") && !url.startsWith("//")) return url;
  return null;
}

export function blocks(body: string): Block[] {
  const out: Block[] = [];
  for (const raw of body.replace(/\r\n/g, "\n").split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const bullet = BULLET.exec(line);
    const numbered = NUMBERED.exec(line);
    const kind = bullet ? "ul" : numbered ? "ol" : "p";
    const item = bullet ? bullet[1] : numbered ? numbered[2] : line;
    const last = out[out.length - 1];
    if (kind !== "p" && last?.kind === kind) last.lines.push(item);
    else out.push({ kind, lines: [item] });
  }
  return out;
}

/** Bold and italic inside a run of text (no links). */
function marks(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let n = 0;
  for (const match of text.matchAll(BOLD)) {
    out.push(...italics(text.slice(last, match.index), `${key}-${n++}`));
    out.push(<strong key={`${key}-b${n++}`}>{italics(match[1], `${key}-bi${n}`)}</strong>);
    last = (match.index ?? 0) + match[0].length;
  }
  out.push(...italics(text.slice(last), `${key}-${n}`));
  return out;
}

function italics(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let n = 0;
  for (const match of text.matchAll(ITALIC)) {
    if (match.index! > last) out.push(text.slice(last, match.index));
    out.push(<em key={`${key}-i${n++}`}>{match[1]}</em>);
    last = match.index! + match[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function inline(text: string, key: string, links: boolean): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let n = 0;
  for (const match of text.matchAll(LINK)) {
    out.push(...marks(text.slice(last, match.index), `${key}-${n++}`));
    const url = safeUrl(match[2]);
    out.push(
      url && links ? (
        <a key={`${key}-a${n++}`} href={url} className="font-semibold text-brand-600 underline" onClick={(event) => event.stopPropagation()}>
          {marks(match[1], `${key}-al${n}`)}
        </a>
      ) : url ? (
        <span key={`${key}-a${n++}`} className="font-semibold">
          {marks(match[1], `${key}-al${n}`)}
        </span>
      ) : (
        match[0]
      ),
    );
    last = match.index! + match[0].length;
  }
  out.push(...marks(text.slice(last), `${key}-${n}`));
  return out;
}

/** A message body with its formatting. `links={false}` inside something already clickable (a link cannot sit in a button). */
export function RichText({ text, className = "", links = true }: { text: string; className?: string; links?: boolean }) {
  return (
    <span className={`block space-y-1.5 ${className}`}>
      {blocks(text).map((block, b) =>
        block.kind === "p" ? (
          <span key={b} className="block">
            {inline(block.lines[0], `p${b}`, links)}
          </span>
        ) : block.kind === "ul" ? (
          <ul key={b} className="list-disc space-y-0.5 pl-5">
            {block.lines.map((item, i) => (
              <li key={i}>{inline(item, `u${b}-${i}`, links)}</li>
            ))}
          </ul>
        ) : (
          <ol key={b} className="list-decimal space-y-0.5 pl-5">
            {block.lines.map((item, i) => (
              <li key={i}>{inline(item, `o${b}-${i}`, links)}</li>
            ))}
          </ol>
        ),
      )}
    </span>
  );
}

/** The words without the marks, for one-line summaries such as the Sent list. */
export function plainText(text: string): string {
  return text
    .replace(LINK, "$1")
    .replace(BOLD, "$1")
    .replace(ITALIC, "$1")
    .split("\n")
    .map((line) => line.trim().replace(BULLET, "• $1").replace(NUMBERED, "$1. $2"))
    .filter(Boolean)
    .join(" ");
}
