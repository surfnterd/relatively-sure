"""A small, safe Markdown renderer. Raw HTML in a note is shown as text, never run."""
import html
import re

_SAFE = re.compile(r"^(https?://|mailto:|[^:]*$)", re.I)


def esc(s):
    return html.escape(str(s), quote=True)


def inline(text, link=None):
    """Render one line. `link(target, label)` turns [[wiki links]] into HTML."""
    kept = []

    def keep(markup):
        kept.append(markup)
        return f"\x00{len(kept) - 1}\x00"

    def wiki(m):
        target, _, label = m[1].partition("|")
        return keep(link(target.strip(), label.strip()) if link else esc(label or target))

    def url(m):
        if not _SAFE.match(m[2].strip()):
            return keep(esc(m[1]))
        return keep(f'<a href="{esc(m[2].strip())}" rel="noreferrer">{esc(m[1])}</a>')

    text = text.replace("\x00", "")
    text = re.sub(r"!\[\[[^\[\]]+\]\]", "", text)   # an embedded file: pictures belong under Photos
    text = re.sub(r"\[\[([^\[\]]+)\]\]", wiki, text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))+)\)", url, text)
    text = esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r"(?<![\w_])_(?![\s_])(.+?)(?<![\s_])_(?![\w_])", r"<em>\1</em>", text)
    while "\x00" in text:
        text = re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m[1])], text)
    return text


def plain(text, link):
    """The same words with no markup, for files that hold only text. `link` returns plain words."""
    text = re.sub(r"!\[\[[^\[\]]+\]\]", "", text)
    return re.sub(r"\[\[([^\[\]|]+)(?:\|([^\[\]]*))?\]\]", lambda m: link(m[1].strip(), (m[2] or "").strip()), text)


def blocks(text, link=None):
    out = []
    for chunk in re.split(r"\n\s*\n", text.strip()):
        lines = [l.rstrip() for l in chunk.split("\n") if l.strip()]
        if not lines:
            continue
        if m := re.match(r"(#{1,6})\s+(.*)", lines[0]):
            out.append(f"<h3>{inline(m[2], link)}</h3>")
            lines = lines[1:]
        if not lines:
            continue
        if all(re.match(r"\s*[-*]\s+", l) for l in lines):
            items = [re.sub(r"^\s*[-*]\s+", "", l) for l in lines]
            out.append("<ul>" + "".join(f"<li>{inline(i, link)}</li>" for i in items) + "</ul>")
        elif all(re.match(r"\s*\d+[.)]\s+", l) for l in lines):
            items = [re.sub(r"^\s*\d+[.)]\s+", "", l) for l in lines]
            out.append("<ol>" + "".join(f"<li>{inline(i, link)}</li>" for i in items) + "</ol>")
        elif all(l.startswith(">") for l in lines):
            lines[0] = re.sub(r"^>\s*\[![\w-]+\][+-]?\s*", "> ", lines[0])   # Obsidian's [!note] boxes
            out.append(f"<blockquote><p>{inline(' '.join(l.lstrip('> ') for l in lines), link)}</p></blockquote>")
        else:
            body = inline(" ".join(l.strip() for l in lines), link)
            if body.strip():
                out.append(f"<p>{body}</p>")
    return "\n".join(out)
