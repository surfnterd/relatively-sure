"""Bring a tree in from other family history software, and take it out again."""
import re
import unicodedata
from pathlib import Path

from . import dates
from .text import plain


def _decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        if re.search(rb"\n?1 CHAR ANSEL", raw[:2000]):
            raise SystemExit("This file uses the old ANSEL lettering. Export it again as UTF-8 and try that file.")
        return raw.decode("cp1252", errors="replace")


def records(text):
    """Turn GEDCOM lines into nested [tag, value, id, children]."""
    roots, stack = [], []
    for line in text.splitlines():
        m = re.match(r"\s*(\d+)\s+(?:(@[^@]+@)\s+)?([A-Za-z0-9_]+)(?: (.*))?$", line)
        if not m:
            continue
        level, node = int(m[1]), [m[3].upper(), m[4] or "", m[2] or "", []]
        del stack[level:]
        if node[0] in ("CONC", "CONT") and stack:
            stack[-1][1] += ("\n" if node[0] == "CONT" else "") + node[1]
            continue
        (stack[-1][3] if stack else roots).append(node)
        stack.append(node)
    return roots


class _Reader:
    """Hands out the parts of a record and remembers which were used, so nothing is lost in silence."""
    QUIET = {"CHAN", "_UID", "UID", "RIN", "REFN", "FAMS", "FAMC", "GIVN", "SURN", "HUSB", "WIFE", "CHIL", "TYPE"}

    def __init__(self):
        self.used = set()

    def all(self, node, tag):
        got = [c for c in node[3] if c[0] == tag]
        self.used |= {id(c) for c in got}
        return got

    def first(self, node, *path):
        for tag in path:
            node = next((c for c in node[3] if c[0] == tag), None)
            if node is None:
                return ""
            self.used.add(id(node))
        return node[1].strip()

    def unused(self, node, path=()):
        for c in node[3]:
            here = path + (c[0],)
            if id(c) in self.used:
                yield from self.unused(c, here)
            elif c[0] not in self.QUIET:
                yield " ".join(here)


def slug(text):
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


_EVENTS = {
    "MARR": "Married", "DIV": "Divorced", "BAPM": "Baptised", "CHR": "Christened", "BURI": "Buried",
    "EMIG": "Emigrated", "IMMI": "Arrived as an immigrant", "CENS": "Listed in the census", "RESI": "Living here",
    "OCCU": "Work", "GRAD": "Graduated", "NATU": "Became a citizen", "PROB": "Will proved", "RETI": "Retired", "EVEN": "",
}


def _oneline(s):
    return re.sub(r"\s+", " ", s).strip()


def _quoted(s):
    """A field value that will read back as the same words."""
    return '"' + s.replace('"', "'") + '"' if re.search(r"^[\[\"'#]|(^|\s)#", s) else s


def _fact(when, text, source):
    source = _oneline(source).replace("(", "[").replace(")", "]")
    return f"- {when}: {_oneline(text)}" + (f" (on record; {source})" if source else "")


def import_file(path, folder):
    """Write one note per person. Returns (how many, what could not be carried over)."""
    folder = Path(folder)
    people_dir = folder / "people"
    if people_dir.exists() and any(people_dir.glob("*.md")):
        raise SystemExit(f"{people_dir} already has notes in it. Import into a new folder, so nothing is overwritten.")
    recs = records(_decode(Path(path).read_bytes()))
    people = {r[2]: r for r in recs if r[0] == "INDI"}
    families = [r for r in recs if r[0] == "FAM"]
    if not people:
        raise SystemExit("No people found in that file. Is it a GEDCOM (.ged) file?")
    get = _Reader()
    titles = {r[2]: get.first(r, "TITL") for r in recs if r[0] == "SOUR"}
    shared_notes = {r[2]: r[1] for r in recs if r[0] in ("NOTE", "SNOTE")}

    def source(node):
        names = []
        for c in get.all(node, "SOUR"):
            name = titles.get(c[1].strip(), "" if c[1].startswith("@") else c[1]) or "a source with no title"
            page = get.first(c, "PAGE")
            names.append(_oneline(name) + (f", {_oneline(page)}" if page else ""))
        return "; ".join(dict.fromkeys(names))

    def note(node):
        found = [n[1].strip() for n in get.all(node, "NOTE") + get.all(node, "SNOTE")]
        return [t for t in (shared_notes.get(n, "" if re.fullmatch(r"@[^@]+@", n) else n) for n in found) if t.strip()]

    def life(e, label):
        """One line for the Life part, with everything the record says about it."""
        raw = get.first(e, "DATE")
        when = dates.parse(raw)
        parts = [label, _oneline(e[1]) if e[1] not in ("", "Y") else "", _oneline(get.first(e, "PLAC"))]
        parts += [f"Cause: {_oneline(c[1])}" for c in get.all(e, "CAUS")] + [f"Aged {_oneline(c[1])}" for c in get.all(e, "AGE")]
        parts += [_oneline(n) for n in note(e)]
        if raw and not when:
            parts.append(f"The date reads: {_oneline(raw)}")
        return when.key if when else (9999,), _fact(when.iso() if when else "Date not known", ". ".join(p.rstrip(".") for p in parts if p), source(e))

    ids, taken = {}, set()
    for ref, r in people.items():
        name = _oneline(get.first(r, "NAME").replace("/", " ")) or "Unknown"
        born = dates.parse(get.first(r, "BIRT", "DATE"))
        base = pick = "-".join(x for x in (slug(name) or "person", str(born.year) if born else "") if x)
        n = 2
        while pick in taken:
            pick, n = f"{base}-{n}", n + 1
        taken.add(pick)
        ids[ref] = (pick, name)

    father, mother, partners, married, events = {}, {}, {}, {}, {}
    for f in families:
        h, w = get.first(f, "HUSB"), get.first(f, "WIFE")
        for c in get.all(f, "CHIL"):
            kid = c[1].strip()
            if h in ids:
                father.setdefault(kid, h)
            if w in ids:
                mother.setdefault(kid, w)
        wed = bool(get.all(f, "MARR"))
        for a, b in ((h, w), (w, h)):
            if a in ids and b in ids:
                (married if wed else partners).setdefault(a, []).append(b)
        told = [life(e, _EVENTS[e[0]] + "{to}") for e in f[3] if e[0] in ("MARR", "DIV") and get.used.add(id(e)) is None]
        told += [((9999,), f"- Date not known: {_oneline(n)}") for n in note(f)]
        for a, b in ((h, w), (w, h)):
            if a in ids:
                to = f" {ids[b][1]}" if b in ids else ""
                events.setdefault(a, []).extend((k, t.replace("Married{to}", "Married" + to).replace("{to}", "")) for k, t in told)

    people_dir.mkdir(parents=True, exist_ok=True)
    for ref, r in people.items():
        pid, name = ids[ref]
        head = [f"name: {_quoted(name)}"]
        if nick := get.first(r, "NAME", "NICK"):
            head.append(f"known-as: {_quoted(_oneline(nick))}")
        if (sex := get.first(r, "SEX")[:1].lower()) in ("m", "f"):
            head.append(f"sex: {sex}")
        lines, living = list(events.get(ref, [])), False
        for tag, key in (("BIRT", "born"), ("DEAT", "died")):
            got = get.all(r, tag)
            if not got:
                continue
            raw, place = get.first(got[0], "DATE"), _oneline(get.first(got[0], "PLAC"))
            if key == "died" and re.search(r"living|alive", raw + got[0][1], re.I):
                living = True
                continue
            if key == "died" and not got[0][3] and got[0][1].strip().upper() != "Y":
                continue   # an empty DEAT is only a blank box in somebody's program
            when = dates.parse(raw)
            if when:
                head.append(f"{key}: {when.iso()}")
            elif key == "died":
                head.append("died: yes")
            if place:
                head.append(f"{key}-at: {_quoted(place)}")
            if (raw and not when) or any(c[0] not in ("DATE", "PLAC", "TYPE") for c in got[0][3]) or got[0][1] not in ("", "Y"):
                lines.append(life(got[0], key.title()))
            lines += [life(e, f"{key.title()} (another record)") for e in got[1:]]
        for key, table in (("father", father), ("mother", mother)):
            if ref in table:
                head.append(f"{key}: {ids[table[ref]][0]}")
        for key, table in (("married", married), ("partner", partners)):
            if ref in table:
                head.append(f"{key}: [" + ", ".join(dict.fromkeys(ids[x][0] for x in table[ref])) + "]")
        hush = [c for c in r[3] if c[0] in ("RESN", "_PRIV", "_PRIVATE", "_LIVING", "_LVG")]
        for c in hush:
            get.used.add(id(c))
            said = c[1].strip().lower()
            if c[0] in ("_LIVING", "_LVG"):
                living = living or said not in ("n", "no", "false", "0")
            elif said not in ("n", "no", "false", "0", "locked"):
                head.append("private: yes")
        if living:
            head.append("living: yes")
        for c in r[3]:
            if c[0] in _EVENTS and c[0] not in ("MARR", "DIV"):
                get.used.add(id(c))
                lines.append(life(c, (get.first(c, "TYPE") or "Event") if c[0] == "EVEN" else _EVENTS[c[0]]))
        for c in get.all(r, "FAMC"):
            if kind := get.first(c, "PEDI"):
                if kind.lower() != "birth":
                    lines.append(((9999,), f"- Date not known: {kind.title()} by the parents shown here"))
        body = "\n\n".join(n.strip() for n in note(r))
        body = re.sub(r"^#", r"\\#", body, flags=re.M)
        if lines:
            body += "\n\n## Life\n\n" + "\n".join(t for _, t in sorted(lines, key=lambda x: x[0]))
        if s := source(r):
            body += f"\n\n## Sources\n\n{s}"
        (people_dir / f"{pid}.md").write_text("---\n" + "\n".join(dict.fromkeys(head)) + "\n---\n\n" + body.strip() + "\n", encoding="utf-8")
    lost = {}
    for r in [*people.values(), *families]:
        for tag in get.unused(r):
            tag = "second NAME" if tag == "NAME" else tag
            lost[tag] = lost.get(tag, 0) + 1
    config = folder / "family.toml"
    if not config.exists():
        config.write_text('title = "Our family"\n\n# The person the tree starts from: the name of a note, without .md\n# home = "your-name-1990"\n', encoding="utf-8")
    return len(people), lost


def export(fam):
    """The whole family as GEDCOM 5.5.1 text. The caller hides people first."""
    def link(target, label):
        pid = fam.find(target)
        return "a relative" if pid in fam.hidden_ids else label or (fam.people[pid].name if pid in fam.people else target)

    words = lambda text: plain(text, link)
    refs = {pid: f"@I{i}@" for i, pid in enumerate(sorted(fam.people), 1)}
    blank = {p.id for p in fam.people.values() if not p.has_page and p.private}
    couples = {}
    for p in fam.people.values():
        pair = (p.father if p.father in refs else "", p.mother if p.mother in refs else "")
        if any(pair):
            couples.setdefault(pair, []).append(p.id)
        for q in p.partners:
            if q in refs:
                pair = (p.id, q) if (p.sex == "m" or fam.people[q].sex == "f") else (q, p.id)
                if pair[::-1] not in couples:
                    couples.setdefault(pair, [])
    fams = {pair: f"@F{i}@" for i, pair in enumerate(sorted(couples), 1)}
    out = ["0 HEAD", "1 SOUR RELATIVELY_SURE", "1 GEDC", "2 VERS 5.5.1", "2 FORM LINEAGE-LINKED", "1 CHAR UTF-8", "1 SUBM @U1@"]

    def long(level, tag, text):
        for i, line in enumerate(text.split("\n")):
            head = f"{level} {tag}" if i == 0 else f"{level + 1} CONT"
            out.append(f"{head} {line[:200]}".rstrip())
            for j in range(200, len(line), 200):
                out.append(f"{level + 1} CONC {line[j:j + 200]}")

    for pid, ref in refs.items():
        p = fam.people[pid]
        given, _, last = (p.name, "", "") if p.id in blank else p.name.rpartition(" ")
        out += [f"0 {ref} INDI", f"1 NAME {given} /{last}/" if given else f"1 NAME {last}"]
        if p.sex in ("m", "f"):
            out.append(f"1 SEX {p.sex.upper()}")
        for tag, when, where, happened in (("BIRT", p.born, p.born_at, False), ("DEAT", p.died, p.died_at, not p.living)):
            if when or where or happened:
                out.append(f"1 {tag}" + ("" if when or where else " Y"))
                out += [f"2 DATE {when.gedcom()}"] if when else []
                out += [f"2 PLAC {where}"] if where else []
        for e in p.life:
            out += ["1 EVEN", "2 TYPE Life event"]
            out += [f"2 DATE {e.when.gedcom()}"] if e.when else []
            long(2, "NOTE", words(e.text) + (f" [{'; '.join(x for x in (e.sure, words(e.source)) if x)}]" if e.sure or e.source else ""))
        if p.story:
            long(1, "NOTE", words(p.story))
        for pair, kids in couples.items():
            if pid in kids:
                out.append(f"1 FAMC {fams[pair]}")
            if pid in pair:
                out.append(f"1 FAMS {fams[pair]}")
    for pair, kids in sorted(couples.items(), key=lambda x: fams[x[0]]):
        out.append(f"0 {fams[pair]} FAM")
        out += [f"1 {tag} {refs[x]}" for tag, x in zip(("HUSB", "WIFE"), pair) if x]
        out += [f"1 CHIL {refs[k]}" for k in kids]
        if all(pair) and fam.were_married(*pair):
            out.append("1 MARR Y")
    return "\n".join(out + ["0 @U1@ SUBM", "1 NAME Relatively Sure", "0 TRLR"]) + "\n"
