"""Make the copy of a family that strangers may see, and look for anything that slipped through."""
import html
import re
import unicodedata
from dataclasses import replace
from functools import cache
from pathlib import Path
from urllib.parse import unquote

HIDDEN_LIVING, HIDDEN_PRIVATE = "Living person", "Not shown"
_UNSPACED = re.compile(r"[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]")
_INLINE = r"</?(?:a|b|em|i|span|strong|small)\b[^>]*>"


def hidden(p):
    return p.living or p.private


def public_copy(fam):
    """Living and private people lose everything but their place in the tree."""
    home = fam.public_home or fam.home
    gone = {p.id for p in fam.people.values() if hidden(p)}
    line, queue = set(), [home] if home in fam.people else []
    while queue:
        pid = queue.pop()
        if pid not in line:
            line.add(pid)
            queue += [q for q in fam.people[pid].parents if q in fam.people]
    needed = gone & line
    needed |= {q for p in fam.people.values() if p.id not in gone for q in p.parents if q in gone}
    alias = {pid: f"hidden-{i}" for i, pid in enumerate(sorted(needed), 1)}
    drop = gone - needed
    move = lambda pid: "" if pid in drop else alias.get(pid, pid)
    shown = lambda ids: [q for q in ids if q in fam.people and q not in gone]
    people = {}
    for p in fam.people.values():
        if p.id in drop:
            continue
        links = dict(father=move(p.father), mother=move(p.mother))
        if p.id in alias:
            people[alias[p.id]] = type(p)(id=alias[p.id], name=HIDDEN_LIVING if p.living else HIDDEN_PRIVATE, living=p.living, private=True,
                                          has_page=False, father_sure=p.father_sure, mother_sure=p.mother_sure, **links)
        else:
            people[p.id] = replace(p, partners=shown(p.partners), married=shown(p.married), **links)
    secret = gone | {p.id for p in fam.left_out if hidden(p)}
    return replace(fam, people=people, home=move(home), problems=[], left_out=[], hidden_ids=secret, _ids={}, _near={})


# ---- looking for names -------------------------------------------------------
def _fold(text):
    """Accents, curly quotes, _underscores_ and web addresses all come down to plain words."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf").casefold()
    text = re.sub(r"['’‘ʼ`´]", "", text)
    text = re.sub(r"[.!?;:]+(?=\s)(?<!\b\w\.)|[|<>\n]", " | ", text)      # a sentence end keeps two names apart
    text = re.sub(r"[^\w,|]|_", " ", text)
    return " ".join(text.replace(",", " , ").replace("|", " | ").split())


def _spellings(p, fam, couples):
    """The ways a full name is written: whole, first and last, known-as and last, 'last, first', married."""
    words = _fold(p.name).replace(",", " ").split()
    whole = " ".join(words)
    if _UNSPACED.search(whole):
        return {whole, whole.replace(" ", "")}
    if len(words) < 2:
        return set()
    known = _fold(p.known_as).split()
    firsts, lasts = {words[0]}, {words[-1]}
    if known:
        firsts.add(known[0])
        lasts |= {known[-1]} if len(known) > 1 else set()
    lasts |= {_fold(q.name).split()[-1] for q in couples.get(p.id, ()) if _fold(q.name)}
    if len(words) > 2:      # Mary J. Marsh, M. J. Marsh, M. Jane Marsh
        middle = [w[0] for w in words[1:-1]]
        out = {" ".join([a, *m, b]) for a in (*firsts, words[0][0]) for m in (middle, words[1:-1]) for b in lasts}
    else:
        out = set()
    out |= {whole} | {f"{a} {b}" for a in firsts for b in lasts if a != b} | {f"{b} , {a}" for a in firsts for b in lasts if a != b}
    return out | ({f"{words[-1]} , {' '.join(words[:-1])}"}) | ({" ".join(known)} if len(known) > 1 else set())


def _couples(fam):
    """Everybody's partners, whichever of the two notes says so."""
    people, out = {**{q.id: q for q in fam.left_out}, **fam.people}, {}
    for p in people.values():
        for other in p.partners:
            if other in people:
                out.setdefault(p.id, []).append(people[other])
                out.setdefault(other, []).append(p)
    return out


def _has(text, words):
    if _UNSPACED.search(words):
        return words.replace(" ", "") in text.replace(" ", "")
    return re.search(rf"(?<!\w){re.escape(words)}(?!\w)", text) is not None


def _texts(site):
    """Everything a visitor or a search engine could read, page by page."""
    if isinstance(site, str):
        return {"the file": _fold(re.sub(r"(?m)^\d+ (@\S+@ )?\w+ ?", " | ", re.sub(r"\n\d+ CONT ?", " ", re.sub(r"\n\d+ CONC ", "", site))))}
    out = {}
    for f in Path(site).rglob("*"):
        if f.is_file() and f.suffix in (".html", ".json", ".txt", ".toml", ".svg") and "fonts" not in f.parts:
            raw = f.read_text(encoding="utf-8")
            values = " | ".join(re.findall(r"=\"([^\"]*)\"", raw))
            body = re.sub(r"<[^>]+>", " | ", re.sub(_INLINE, "", raw))
            out[f.relative_to(site).as_posix()] = _fold(unquote(html.unescape(f"{body} | {values} | {f.stem}")))
    return out


def _finder(texts):
    """A function giving the pages that hold some words. It only reads pages that hold every one of them."""
    index = {}
    for where, text in texts.items():
        for word in set(text.split()):
            index.setdefault(word, set()).add(where)

    @cache
    def pages(words):
        if _UNSPACED.search(words):
            return [where for where, t in texts.items() if _has(t, words)]
        few = sorted((index.get(w, set()) for w in words.split()), key=len)
        both = set.intersection(*few) if few else set()
        return [where for where in texts if where in both and _has(texts[where], words)] if both else []
    return pages


def search(fam, site):
    """(found, look): names that must not be there, and things only a person can settle."""
    texts = _texts(site)
    on = _finder(texts)
    everyone = list(fam.people.values()) + list(fam.left_out)
    secret, shown = [p for p in everyone if hidden(p)], [p for p in fam.people.values() if not hidden(p)]
    couples = _couples(fam)
    fine = {s for p in shown for s in _spellings(p, fam, couples)} | {_fold(n) for n in fam.allow_names}
    first = lambda p: {w[0] for w in (_fold(p.name).split(), _fold(p.known_as).split()) if w}
    shown_first = {x for p in shown for x in first(p)}
    found, look = [], set()
    for p in secret:
        spellings = _spellings(p, fam, couples)
        for words in sorted(spellings):
            pages = on(words)
            if pages and words in fine:
                look.add((words, "is also a way to write the name of somebody shown, or you allowed it", tuple(pages)))
            elif pages:
                found += [(p, where) for where in pages]
        short = {f"{w.split()[0][0]} {w.split()[-1]}" for w in spellings if len(w.split()) > 1 and "," not in w and not _UNSPACED.search(w)}
        for words in sorted(short):
            pages = on(words)
            if pages:
                look.add((words, "could be somebody hidden", tuple(pages)))
        for word in first(p):
            if len(word) > 1 or _UNSPACED.search(word):
                pages = on(word)
                if pages:
                    why = "is the first name of somebody hidden" + (", and of somebody shown" if word in shown_first else "")
                    look.add((word, why, tuple(pages)))
    photos = {}
    for p in secret:
        for f in [p.photo] + [x.file for x in p.photos]:
            if f and (path := fam.find_photo(f)):
                photos.setdefault(path, p)
    for p in shown:
        for f in [p.photo] + [x.file for x in p.photos]:
            if f and (path := fam.find_photo(f)) in photos:
                look.add((f, "is a photo that a hidden person's note uses too", (p.name,)))
    found = list(dict.fromkeys((p.id, p.name, p.living, where) for p, where in found))
    return found, sorted(look), len(texts)
