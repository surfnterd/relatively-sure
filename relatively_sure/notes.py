"""Read a folder of Markdown notes, one per person, into a Family."""
import difflib
import re
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from PIL import Image

from . import dates

# How sure we are, from solid to dotted. The words are the ones people write in notes.
SOLID = ("proven", "on record")
DASHED = ("very likely", "likely")
DOTTED = ("possible", "family story", "disputed")
SURENESS = SOLID + DASHED + DOTTED
UNSAID = "unsaid"   # nobody has said how sure they are, so the page must not pretend to know
OLDEST = 110   # someone born longer ago than this, with no death found, is taken to have died


def line_style(sure):
    return "solid" if sure in SOLID else "dashed" if sure in DASHED else "dotted" if sure in DOTTED else UNSAID


@dataclass
class Event:
    when: dates.Date | None
    when_text: str
    text: str
    sure: str = ""
    source: str = ""


@dataclass
class Photo:
    file: str
    caption: str = ""
    credit: str = ""


@dataclass
class Person:
    id: str
    name: str
    path: Path | None = None
    sex: str = ""
    born: dates.Date | None = None
    died: dates.Date | None = None
    born_at: str = ""
    died_at: str = ""
    known_as: str = ""
    father: str = ""
    mother: str = ""
    father_sure: str = ""
    mother_sure: str = ""
    partners: list = field(default_factory=list)
    photo: str = ""
    focus: str = ""
    crop: str = ""
    living: bool = False
    private: bool = False
    on_tree: bool = False
    story: str = ""
    life: list = field(default_factory=list)
    questions: list = field(default_factory=list)
    photos: list = field(default_factory=list)
    has_page: bool = True
    married: list = field(default_factory=list)   # the partners a note says they married
    is_person: bool = True                        # the note has at least one field about a person
    unread: list = field(default_factory=list)    # things in the note we could not make sense of

    @property
    def parents(self):
        return [p for p in (self.father, self.mother) if p]

    @property
    def years(self):
        if self.born and self.died:
            return f"{self.born.short} to {self.died.short}"
        if self.born:
            return f"born {self.born.short}"
        return f"died {self.died.short}" if self.died else ""


@dataclass
class Family:
    folder: Path
    title: str = "Our family"
    intro: str = ""
    home: str = ""
    hero: str = ""
    hero_caption: str = ""
    hero_focus: str = ""
    hero_text: str = ""
    photo_folders: list = field(default_factory=list)
    people: dict = field(default_factory=dict)
    problems: list = field(default_factory=list)
    public_home: str = ""
    allow_names: list = field(default_factory=list)
    left_out: list = field(default_factory=list)      # people with a note that is not on the site
    hidden_ids: set = field(default_factory=set)      # in a public copy: who a link must not name
    _ids: dict = field(default_factory=dict, repr=False)
    _near: dict = field(default_factory=dict, repr=False)

    def find(self, target):
        """The note a [[link]] means: 'people/Ada Finch#Life' and 'ada finch' both find 'Ada Finch'."""
        if target in self.people or target in self.hidden_ids:
            return target
        if not self._ids:
            self._ids = {_plain_id(i): i for i in [*self.hidden_ids, *self.people]}
        return self._ids.get(_plain_id(target), "")

    def _index(self):
        if self._near.get("count") != len(self.people):
            kids, partners = {}, {}
            for p in self.people.values():
                for x in p.parents:
                    kids.setdefault(x, []).append(p)
                for a, b in [(p.id, x) for x in p.partners] + [(p.father, p.mother)]:
                    if a in self.people and b in self.people:
                        partners.setdefault(a, {})[b] = 1
                        partners.setdefault(b, {})[a] = 1
            self._near = {"count": len(self.people), "kids": kids, "partners": partners}
        return self._near

    def children(self, pid):
        return sorted(self._index()["kids"].get(pid, []), key=lambda p: (p.born.key if p.born else (9999,), p.name))

    def siblings(self, pid):
        me = self.people[pid]
        sibs = {k.id: k for x in me.parents for k in self._index()["kids"].get(x, []) if k.id != pid}
        return sorted(sibs.values(), key=lambda p: (p.born.key if p.born else (9999,), p.name))

    def partners(self, pid):
        return [self.people[x] for x in self._index()["partners"].get(pid, {})]

    def were_married(self, a, b):
        """Only when a note says so. Having a child together does not prove a wedding."""
        a, b = self.people[a], self.people[b]
        if b.id in a.married or a.id in b.married:
            return True
        for one, other in ((a, b), (b, a)):
            for e in one.life:
                if re.match(r"(re-?)?married\b", e.text, re.I) and not re.search(r"\bnever\b", e.text, re.I):
                    if other.name.split()[0].lower() in e.text.lower() or other.id in e.text or len(self.partners(one.id)) == 1 and len(e.text.split()) < 3:
                        return True
        return False

    def half(self, a, b):
        """Half brother or sister, when both of the other parents are known to differ."""
        a, b = self.people[a], self.people[b]
        return bool((a.father and b.father and a.father != b.father) or (a.mother and b.mother and a.mother != b.mother))

    def find_photo(self, name):
        for folder in self.photo_folders:
            base = folder.resolve()
            path = (folder / name).resolve()
            if path.is_file() and base in path.parents:
                return path
        return None


def _plain_id(text):
    return re.sub(r"[\s_-]+", " ", re.sub(r"\.md$", "", str(text).split("#")[0].strip().split("/")[-1], flags=re.I)).strip().lower()


def _value(raw):
    raw = raw.strip()
    if raw[:1] not in ("\"", "'"):
        raw = re.sub(r"(^|\s)#.*$", "", raw).strip()
    elif m := re.match(r"(\"[^\"]*\"|'[^']*')\s+#.*$", raw):
        raw = m[1]
    if raw.startswith("[") and raw.endswith("]") and not raw.startswith("[["):
        return [_value(x) for x in re.split(r",(?![^\[]*\]\])", raw[1:-1]) if x.strip()]
    if len(raw) > 1 and raw[0] == raw[-1] and raw[0] in "\"'":
        raw = raw[1:-1]
    m = re.fullmatch(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", raw)
    return m[1].strip() if m else raw


def front_matter(text):
    """Split a note into its fields and its body."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    text = re.sub(r"\A\s*\n(?=---[ \t]*\n)", "", text)
    m = re.match(r"---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", text, re.S)
    if not m:
        return {}, text
    fields, key = {}, None
    for line in m[1].split("\n"):
        if item := re.match(r"\s+-\s+(.*)|-\s+(.*)", line):
            if key:
                if not isinstance(fields[key], list):
                    fields[key] = [fields[key]] if fields[key] else []
                fields[key].append(_value(item[1] or item[2] or ""))
        elif pair := re.match(r"([A-Za-z][\w -]*?)\s*:(.*)$", line):
            key = pair[1].strip().lower().replace("_", "-").replace(" ", "-")
            fields[key] = _value(pair[2] or "")
    return fields, text[m.end():]


def _yes(v):
    return str(v).strip().lower() in ("yes", "true", "1")


def _no(v):
    return str(v).strip().lower().rstrip(".") in ("no", "n", "false", "off", "0")


def _private(fields):
    """Anything but nothing or a clear no is private, so a slip of the pen never publishes someone."""
    said = [v for k, v in fields.items() if k.startswith("priv") and v not in ("", [])]
    return any(not _no(v) for v in said)


def _read(path):
    """(text, what was wrong with the file)."""
    raw = path.read_bytes()
    for how in ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            return raw.decode(how), ""
        except UnicodeDecodeError:
            pass
    return raw.decode("cp1252", errors="replace"), "is not saved as UTF-8, so check its accents"


# what people write by mistake, or in other tools
_FIELDS = ("name title sex born birth died death born-at birthplace died-at deathplace known-as father mother father-sure mother-sure "
           "parents-sure partner partners married photo photo-focus photo-crop living private on-tree").split()
_MEANT = {"mom": "mother", "mum": "mother", "dad": "father", "wife": "married", "husband": "married", "spouse": "married", "gender": "sex",
          "birthdate": "born", "birth-date": "born", "dob": "born", "deathdate": "died", "death-date": "died", "nickname": "known-as", "image": "photo"}
_PERSON = {"name", "sex", "born", "birth", "died", "death", "father", "mother", "partner", "partners", "married", "living", "private", "known-as"}


def _list(v):
    return [x for x in (v if isinstance(v, list) else [v]) if x]


def sections(body, level):
    """Split a body on its headings of one level: {'' : opening text, 'life': ...}."""
    parts = re.split(rf"^{'#' * level}[ \t]+(.+?)[ \t]*#*$", body, flags=re.M)
    out = {"": parts[0]}
    for title, text in zip(parts[1::2], parts[2::2]):
        out[title.strip().lower()] = out.get(title.strip().lower(), "") + text
    return out


def _last_brackets(text):
    """Split 'He sailed. (likely; ship list)' into its text and the last brackets."""
    if not text.endswith(")"):
        return text, ""
    depth = 0
    for i in range(len(text) - 1, -1, -1):
        depth += (text[i] == ")") - (text[i] == "(")
        if depth == 0:
            # the brackets of a [label](link) are not ours
            return (text, "") if i and text[i - 1] == "]" else (text[:i].rstrip(), text[i + 1:-1].strip())
    return text, ""


def parse_event(line):
    when, colon, rest = line.partition(":")
    if not colon or len(when) > 40:
        return Event(None, "", line.strip())
    stamp = dates.parse(when.strip(" *"))
    if not stamp and not re.match(r"[\s*]*(about|before|after|\d|the )", when, re.I):
        return Event(None, "", line.strip())
    text, note = _last_brackets(rest.strip(" *"))
    first, _, source = note.partition(";")
    if first.strip().lower() in SURENESS:
        return Event(stamp, when.strip(" *"), text, first.strip().lower(), source.strip())
    return Event(stamp, when.strip(" *"), rest.strip(" *"))


def _after_the_list(text):
    """Split a list from the paragraphs written under it, which belong to the story."""
    bullets = list(re.finditer(r"^\s*[-*]\s", text, re.M))
    gap = re.compile(r"\n[ \t]*\n+(?=\S)").search(text, bullets[-1].end()) if bullets else None
    return (text[:gap.start()], text[gap.end():].strip()) if gap else (text, "")


def _bullets(text):
    items = []
    for line in text.split("\n"):
        if m := re.match(r"\s*[-*]\s+(.*)", line):
            items.append(m[1].strip())
        elif line.strip() and items:
            items[-1] += " " + line.strip()
    return items


def _photos(text):
    found = [(m.start(), Photo(m[2].strip(), m[1].strip(), (m[3] or "").strip()))
             for m in re.finditer(r'!\[((?:[^\[\]]|\[\[[^\]]*\]\])*)\]\(([^)"]+?)(?:\s+"([^"]*)")?\)', text)]
    for m in re.finditer(r"!\[\[([^\]|]+)(?:\|([^\]]*))?\]\]", text):   # the way Obsidian writes them
        caption = "" if re.fullmatch(r"[\dx]*", m[2] or "") else m[2]
        found.append((m.start(), Photo(m[1].split("/")[-1].strip(), caption.strip())))
    return [p for _, p in sorted(found, key=lambda x: x[0])]


def _without_comments(text):
    """%% notes to self %% and <!-- these --> are hidden by editors, so they must be hidden here."""
    text = re.sub(r"%%.*?(%%|\Z)", "", text, flags=re.S)
    return re.sub(r"<!--.*?(-->|\Z)", "", text, flags=re.S)


def read_person(path, page_section="", today=None):
    text, wrong = _read(path)
    fields, body = front_matter(text)
    unread = [wrong] if wrong else []
    if not fields and re.match(r"\s*---", text):
        unread.append("the part between the --- lines could not be read. It needs a line of --- before it and after it")
    for key in fields:
        near = _MEANT.get(key) or next(iter(difflib.get_close_matches(key, _FIELDS, 1, .82)), "")
        if key not in _FIELDS and near:
            unread.append(f"'{key}' is not a field. Did you mean '{near}'?")
    body = _without_comments(body)
    get = lambda *names: next((fields[n] for n in names if fields.get(n)), "")
    level, has_page = 2, True
    if page_section:
        body = sections(body, 2).get(page_section.lower())
        has_page, level, body = body is not None, 3, body or ""
    else:
        body = re.sub(r"\A\s*# .+\n", "", body)
    parts = sections(body, level)
    life, under = _after_the_list(parts.pop("life", ""))
    questions = parts.pop("still to find out", "")
    photos = parts.pop("photos", "")
    story = parts.pop("")
    story = f"{story.rstrip()}\n\n{under}" if under else story
    story += "".join(f"\n\n### {title[:1].upper() + title[1:]}\n\n{text.strip()}" for title, text in parts.items())
    p = Person(
        id=path.stem, path=path, name=str(get("name", "title") or path.stem.replace("-", " ").title()),
        sex=str(get("sex")).lower()[:1], born=dates.parse(get("born", "birth")), died=dates.parse(get("died", "death")), unread=unread,
        born_at=str(get("born-at", "birthplace")), died_at=str(get("died-at", "deathplace")),
        known_as=str(get("known-as")), father=str(get("father")), mother=str(get("mother")),
        father_sure=str(get("father-sure", "parents-sure")).lower(), mother_sure=str(get("mother-sure", "parents-sure")).lower(), 
        partners=list(dict.fromkeys(_list(fields.get("partner", "")) + _list(fields.get("partners", "")) + _list(fields.get("married", "")))), married=_list(fields.get("married", "")),
        photo=str(get("photo")), focus=str(get("photo-focus")), crop=str(get("photo-crop")), private=_private(fields), on_tree=_yes(get("on-tree")),
        story=story.strip(), life=[parse_event(b) for b in _bullets(life)], questions=_bullets(questions),
        photos=_photos(photos), has_page=has_page, is_person=bool(_PERSON & set(fields)))
    this_year = (today or date.today()).year
    for key, when in (("born", p.born), ("died", p.died)):
        raw = get(key, "birth" if key == "born" else "death")
        if raw and not when and not (key == "died" and (_said_dead(fields) or str(raw).strip().lower() in ("?", "unknown", "no"))):
            unread.append(f"{key} is '{raw}', which is not a date Relatively Sure can read. Try 1861, 1861-03-12 or 'about 1861'")
    if "living" in fields and fields["living"] != "":
        # anything but a clear no counts as living, so a slip of the pen never publishes someone
        p.living = not _no(fields["living"])
    elif p.died or _said_dead(fields):
        p.living = False
    else:
        p.living = not (p.born and this_year - p.born.latest > OLDEST)
    return p


def _said_dead(fields):
    # '?' and 'unknown' are left alone: they often mean "I do not know if they have died"
    return str(fields.get("died") or fields.get("death") or "").strip().lower().rstrip(".") in ("yes", "y", "true", "dead", "deceased")


def load(folder, today=None):
    folder = Path(folder)
    config = {}
    if (folder / "family.toml").is_file():
        try:
            config = tomllib.loads(_read(folder / "family.toml")[0])
        except tomllib.TOMLDecodeError as e:
            raise SystemExit(f"family.toml has a mistake in it: {e}")
    config = {k.replace("_", "-"): v for k, v in config.items()}
    inside = lambda key, default: [folder / Path(p).expanduser() for p in _list(config.get(key, default))]
    fam = Family(folder=folder, photo_folders=inside("photos", ["photos", "."]))
    for key in ("title", "intro", "home", "hero", "hero-caption", "hero-focus", "hero-text", "public-home"):
        if key in config:
            setattr(fam, key.replace("-", "_"), str(config[key]))
    section, only = config.get("page-section", ""), set(config.get("only", []))
    skip = set(config.get("skip", []))
    fam.allow_names = _list(config.get("allow-names", []))
    include = config.get("include-without-page", False)
    for where in inside("people", "people"):
        for path in sorted(where.glob("*.md")):
            if path.stem.lower() in ("index", "readme"):
                continue
            p = read_person(path, section, today)
            if path.stem in skip or (only and path.stem not in only) or (section and not p.has_page and not include):
                if p.is_person:
                    fam.left_out.append(p)   # not on the site, but their name is still looked for
                continue
            if p.id in fam.people:
                fam.problems.append(f"{p.id}: two notes have this file name")
            fam.people[p.id] = p
    for p in fam.people.values():
        p.father, p.mother = fam.find(p.father) or p.father, fam.find(p.mother) or p.mother
        p.partners = list(dict.fromkeys(fam.find(x) or x for x in p.partners))
        p.married = [fam.find(x) or x for x in p.married]
    _infer_sex(fam)
    for key in ("home", "public_home"):
        wanted = getattr(fam, key)
        if wanted and not fam.find(wanted):
            fam.problems.append(f"family.toml: {key.replace('_', '-')} is '{wanted}', but there is no note with that name")
        setattr(fam, key, fam.find(wanted) if wanted else "")
    if not fam.home and fam.people:
        fam.home = max(fam.people.values(), key=lambda p: p.born.key if p.born else (0,)).id
    fam.problems += check(fam)
    return fam


def _infer_sex(fam):
    for p in list(fam.people.values()):
        for parent, sex in ((p.father, "m"), (p.mother, "f")):
            if parent in fam.people and not fam.people[parent].sex:
                fam.people[parent].sex = sex


def readable(path):
    try:
        with Image.open(path):
            return True
    except (OSError, ValueError, Image.DecompressionBombError):
        return False


def check(fam):
    """Things in the notes that cannot be right, in plain words."""
    out = []
    people = fam.people
    if fam.hero and not fam.find_photo(fam.hero):
        out.append(f"family.toml: hero photo '{fam.hero}' not found")
    for p in people.values():
        out += [f"{p.id}: {wrong}" for wrong in p.unread]
        for role, pid in (("father", p.father), ("mother", p.mother)):
            if pid and pid not in people:
                out.append(f"{p.id}: {role} is '{pid}', but there is no note with that name")
            elif pid:
                q = people[pid]
                if p.born and q.born and p.born.year - q.born.year < 13:
                    out.append(f"{p.id}: born {p.born.short}, but {role} {pid} was born {q.born.short}")
                grace = 1 if role == "father" else 0
                if p.born and q.died and p.born.year > q.died.year + grace:
                    out.append(f"{p.id}: born {p.born.short}, after {role} {pid} died in {q.died.short}")
        for pid in p.partners:
            if pid not in people:
                out.append(f"{p.id}: partner is '{pid}', but there is no note with that name")
        if p.born and p.died:
            if p.died.key[:1] < p.born.key[:1]:
                out.append(f"{p.id}: died {p.died.short}, before being born in {p.born.short}")
            elif p.died.year - p.born.year > OLDEST:
                out.append(f"{p.id}: would have lived to {p.died.year - p.born.year}")
        for word in {p.father_sure, p.mother_sure} - {""} - set(SURENESS):
            out.append(f"{p.id}: how sure the parents are is '{word}', use one of: {', '.join(SURENESS)}")
        for e in p.life:
            if e.when and p.born and e.when.year < p.born.year:
                out.append(f"{p.id}: '{e.when_text}' in Life is before they were born")
        for f in [p.photo] + [x.file for x in p.photos]:
            path = fam.find_photo(f) if f else None
            if f and not path:
                out.append(f"{p.id}: photo '{f}' not found")
            elif path and not readable(path):
                out.append(f"{p.id}: photo '{f}' cannot be opened, so it is left out. Save it as JPEG or PNG")
    state = {}
    for start in people:
        if start in state:
            continue
        stack = [(start, iter([q for q in people[start].parents if q in people]))]
        state[start] = "open"
        while stack:
            pid, rest = stack[-1]
            nxt = next(rest, None)
            if nxt is None:
                state[pid] = "done"
                stack.pop()
            elif state.get(nxt) == "open":
                out.append(f"{nxt}: is their own ancestor, through {pid}")
            elif nxt not in state:
                state[nxt] = "open"
                stack.append((nxt, iter([q for q in people[nxt].parents if q in people])))
    return out
