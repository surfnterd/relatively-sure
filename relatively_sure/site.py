"""Turn a Family into a folder of web pages."""
import hashlib
import json
import re
import shutil
from importlib import resources
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageOps

from . import relate
from .notes import SURENESS, UNSAID, line_style, readable
from .text import blocks, esc, inline, plain

NAV = (("index", "Tree"), ("branches", "Branches"), ("people", "People"), ("photos", "Photos"), ("places", "Places"), ("questions", "Still to find out"))


class Site:
    def __init__(self, fam, out, public=False):
        self.fam, self.out, self.public = fam, Path(out), public
        self.made = {}
        home = fam.people.get(fam.home)
        self.home_name = "" if not home or home.private and public else (home.known_as or home.name.split()[0])

    # ---- pictures -------------------------------------------------------
    def picture(self, name, width, crop=""):
        """A smaller copy with camera details and location removed. Returns its address."""
        path = self.fam.find_photo(name) if name else None
        if not path or not readable(path):
            return ""
        key = (str(path), width, crop)
        if key not in self.made:
            digest = hashlib.sha256(path.read_bytes() + repr((width, crop)).encode()).hexdigest()[:12]
            target = self.out / "img" / f"{digest}.jpg"
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with Image.open(path) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    box = [float(x) / 100 for x in re.findall(r"[\d.]+", crop)]
                    if len(box) == 4 and box[0] < box[2] <= 1 and box[1] < box[3] <= 1:
                        im = im.crop((int(box[0] * im.width), int(box[1] * im.height), int(box[2] * im.width), int(box[3] * im.height)))
                    im.thumbnail((width, width * 2))
                    clean = Image.new("RGB", im.size)
                    clean.paste(im)
                    clean.save(target, "JPEG", quality=84, optimize=True, progressive=True)
            self.made[key] = f"img/{digest}.jpg"
        return self.made[key]

    # ---- links ----------------------------------------------------------
    def open_page(self, p):
        return p.id in self.fam.people and p.has_page and not (self.public and p.private)

    @staticmethod
    def address(p):
        return f"person/{quote(p.id)}.html"

    def person_link(self, p, up="", label=""):
        text = esc(label or p.name)
        return f'<a href="{up}{self.address(p)}">{text}</a>' if self.open_page(p) else text

    def wiki(self, up):
        def link(target, label):
            pid = self.fam.find(target)
            if pid in self.fam.people:
                return self.person_link(self.fam.people[pid], up, label)
            return "a relative" if pid else esc(label or target)
        return link

    def words(self, text):
        """The same, for places that cannot hold a link, such as a picture's description."""
        def link(target, label):
            pid = self.fam.find(target)
            return label or self.fam.people[pid].name if pid in self.fam.people else "a relative" if pid else label or target
        return plain(text, link)

    def relation(self, p):
        words, path = relate.describe(self.fam, p.id, self.fam.home)
        if not words:
            return "", path
        if self.home_name:
            return f"{self.home_name}’s {words}", path
        return words[:1].upper() + words[1:], path

    # ---- pages ----------------------------------------------------------
    def page(self, name, title, body, up="", here="", cls=""):
        links = "".join(f'<a href="{up}{n}.html"{" aria-current=page" if n == here else ""}>{t}</a>' for n, t in NAV if n in self.pages)
        full = esc(self.fam.title if title == self.fam.title else f"{title}, {self.fam.title}")
        robots = "" if self.public else '<meta name="robots" content="noindex, nofollow">'
        text = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{full}</title>{robots}<meta name="referrer" content="no-referrer">
<link rel="stylesheet" href="{up}assets/style.css"></head>
<body class="{cls}"><a class="skip" href="#main">Skip to the page</a>
<header class="bar"><a class="home" href="{up}index.html">{esc(self.fam.title)}</a><nav aria-label="Main">{links}</nav></header>
<main id="main">
{body}
</main></body></html>
"""
        target = self.out / f"{name}.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def index(self):
        fam = self.fam
        hero = self.picture(fam.hero, 2000)
        over = fam.hero_text in ("dark", "light")
        head = f'<h1>{esc(fam.title)}</h1>'
        top = ""
        if hero:
            pos = f' style="object-position:{fam.hero_focus}"' if re.fullmatch(r"[\d.]+% [\d.]+%", fam.hero_focus) else ""
            top = f'<div class="hero {esc(fam.hero_text) if over else ""}"><img src="{hero}" alt="{esc(self.words(fam.hero_caption))}"{pos}>{head if over else ""}</div>'
        cap = f'<p class="cap">{inline(fam.hero_caption, self.wiki(""))}</p>' if fam.hero_caption else ""
        intro = f'<div class="intro">{"" if over and hero else head}{f"<p>{inline(fam.intro, self.wiki(str()))}</p>" if fam.intro else ""}</div>' if fam.intro or not (over and hero) else ""
        data = json.dumps(self.tree_data(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        used = {line_style(s) for p in fam.people.values() for x, s in ((p.father, p.father_sure), (p.mother, p.mother_sure)) if x in fam.people}
        key = "".join(f'<span><i class="{c}"></i>{t}</span>' for c, t in (("solid", "on record"), ("dashed", "likely"), ("dotted", "possible"), (UNSAID, "not rated yet")) if c in used)
        listing = "".join(f"<li>{self.person_link(p)} {esc(p.years)}</li>" for p in self.by_birth())
        self.page("index", fam.title, f"""{top}{cap}{intro}
<section class="treebox" aria-label="Family tree"><div class="tools"><div class="key">{key}</div>
<div class="ctl" hidden><button type="button" id="back" hidden></button><span id="lines-label">Family lines</span><button type="button" id="less" aria-label="Show fewer lines">&minus;</button><output id="lines" aria-labelledby="lines-label"></output><button type="button" id="more" aria-label="Show more lines">+</button></div></div>
<div class="frame"><div class="years" aria-hidden="true"></div><div class="scroll" tabindex="0" role="group" aria-label="Family tree, oldest at the top"><div class="tree"></div></div></div>
<noscript><ul>{listing}</ul></noscript>{'<p class="wider"><a href="branches.html">Brothers, sisters, cousins and their families</a></p>' if self.tops else ''}</section>
<script type="application/json" id="family">{data}</script><script src="assets/tree.js"></script>""", here="index", cls="dark")

    def tree_data(self):
        out = {}
        for p in self.fam.people.values():
            d = {"n": p.name}
            if self.open_page(p):
                d["u"] = self.address(p)
            if p.known_as:
                d["k"] = p.known_as
            if p.born:
                d["b"], d["y"] = p.born.year, p.born.short
            for key, value in (("f", p.father), ("m", p.mother)):
                if value in self.fam.people:
                    d[key] = value
            for key, sure, who in (("sf", p.father_sure, p.father), ("sm", p.mother_sure, p.mother)):
                if who not in self.fam.people:
                    continue
                if sure in SURENESS:
                    d[key + "w"] = sure
                d[key] = line_style(sure)
            if p.on_tree:
                d["t"] = 1
            if p.private and self.public:
                d["h"] = 1
            if p.sex in ("m", "f"):
                d["x"] = p.sex
            if img := self.picture(p.photo, 220, p.crop):
                d["i"] = img
                if p.focus and not p.crop:
                    d["o"] = p.focus
            out[p.id] = d
        return {"home": self.fam.home, "people": out}

    def by_birth(self):
        return sorted((p for p in self.fam.people.values() if not (self.public and p.private)),
                      key=lambda p: (p.born.key if p.born else (9999,), p.name))

    def life(self, p):
        at = lambda where: "" if not where else f" at {where}" if where[0].isdigit() else f" in {where}"
        rows = []
        given = {e.when.key[0] for e in p.life if e.when and re.match(r"born\b", e.text, re.I)}
        died = any(re.match(r"(died|dies)\b", e.text, re.I) for e in p.life)
        if p.born and p.born.year not in given:
            rows.append((p.born.key, p.born, "Born" + at(p.born_at), "", ""))
        for e in p.life:
            rows.append((e.when.key if e.when else (rows[-1][0] if rows else (0,)), e.when, e.text, e.sure, e.source))
        if (p.died or p.died_at) and not died:
            rows.append((p.died.key if p.died else (9999,), p.died, "Died" + at(p.died_at), "", ""))
        rows.sort(key=lambda r: r[0])
        html = ""
        for _, when, text, sure, source in rows:
            text = text if re.search(r"[.!?][”\"’']?$", text) else text + "."
            proof = " ".join(x for x in (f"<b>{esc(sure[:1].upper() + sure[1:])}</b>" if sure else "", inline(source, self.wiki("../"))) if x)
            day = f"<small>{esc(when.day_month)}</small>" if when and when.day_month else ""
            html += f'<li class="{line_style(sure)}"><time>{esc(when.short) if when else ""}{day}</time><div><p>{inline(text, self.wiki("../"))}</p>{f"<small>{proof}</small>" if proof else ""}</div></li>'
        return f'<ol class="life">{html}</ol>' if html else ""

    def person(self, p):
        up, wiki = "../", self.wiki("../")
        relation, path = self.relation(p)
        story = blocks(p.story, wiki)
        lead, rest = story, ""
        if story.startswith("<p>"):
            cut = story.index("</p>") + 4
            lead, rest = story[:cut].replace("<p>", '<p class="lead">', 1), story[cut:].strip()
        elif story:
            lead, rest = "", story
        photo = ""
        mine = {x.file: x for x in p.photos}
        if p.photo and (src := self.picture(p.photo, 1200)):
            info = mine.pop(p.photo, None)
            text = self.words(". ".join(x.rstrip(".") for x in ((info.caption, info.credit) if info else ()) if x))
            photo = f'<figure class="face"><img src="{up}{src}" alt="{esc(self.words(info.caption) if info and info.caption else p.name)}">{f"<figcaption>{esc(text)}</figcaption>" if text else ""}</figure>'
        others = "".join(self.figure(x, up) for x in mine.values())
        kin = ""
        partners, sibs = self.fam.partners(p.id), self.fam.siblings(p.id)
        named = lambda q: q.id in p.partners or p.id in q.partners
        groups = (("Parents", [self.fam.people[x] for x in p.parents if x in self.fam.people]),
                  ("Married", [q for q in partners if self.fam.were_married(p.id, q.id)]),
                  ("Partner", [q for q in partners if named(q) and not self.fam.were_married(p.id, q.id)]),
                  ("Child with", [q for q in partners if not named(q) and not self.fam.were_married(p.id, q.id)]),
                  ("Children", self.fam.children(p.id)),
                  ("Brothers and sisters", [q for q in sibs if not self.fam.half(p.id, q.id)]),
                  ("Half brothers and sisters", [q for q in sibs if self.fam.half(p.id, q.id)]))
        for label, who in groups:
            who = [q for q in who if not (self.public and q.private)]
            if who:
                kin += f"<div><dt>{label}</dt>"
                for q in who:
                    sure = {p.father: p.father_sure, p.mother: p.mother_sure}.get(q.id, "") if label == "Parents" else ""
                    note = f" <small>({esc(sure)})</small>" if sure in SURENESS and line_style(sure) != "solid" else ""
                    kin += f"<dd>{self.person_link(q, up)}{f' <span>{esc(q.years)}</span>' if q.years else ''}{note}</dd>"
                kin += "</div>"
        line = ""
        if len(path) > 2:
            steps, rows = [self.fam.people[x] for x in path], ""
            for q, after in zip(steps, steps[1:] + [None]):
                sure = {q.father: q.father_sure, q.mother: q.mother_sure}.get(after.id) if after else ""
                if after and sure is None:
                    sure = {after.father: after.father_sure, after.mother: after.mother_sure}.get(q.id, "")
                born = f" <span>{esc(q.born.short)}</span>" if q.born else ""
                rows += f'<li class="{line_style(sure)}">{self.person_link(q, up)}{born}</li>'
            line = f'<h2>{esc("The line to " + self.home_name if self.home_name else "The line")}</h2><ol class="line">{rows}</ol>'
        his = "their" if not p.sex else "his" if p.sex == "m" else "her"
        see = f'<p class="see"><a href="{up}index.html#{quote(p.id)}">See {his} side of the tree</a></p>' if any(x in self.fam.people for x in p.parents) else ""
        asks = f'<h2>Still to find out</h2><ul class="asks">{"".join(f"<li>{inline(q, wiki)}</li>" for q in p.questions)}</ul>' if p.questions else ""
        self.page(f"person/{p.id}", p.name, f"""<article class="person"><div class="top{'' if photo else ' plain'}">{photo}<div class="who"><h1>{esc(p.name)}</h1><p class="sub">{' '.join(f'<span>{esc(x)}</span>' for x in (f'Known as {p.known_as}' if p.known_as and p.known_as != p.name else '', p.years, relation) if x)}</p>{lead}{see}</div></div>
<div class="cols"><div>{self.life(p)}{f'<div class="story">{rest}</div>' if rest else ''}{asks}{f'<h2>Photos</h2><div class="wall">{others}</div>' if others else ''}</div>
<aside>{f'<h2>Family</h2><dl class="kin">{kin}</dl>' if kin else ''}{line}</aside></div></article>""", up=up)

    def figure(self, x, up="", who=""):
        src, big = self.picture(x.file, 700), self.picture(x.file, 2000)
        if not src:
            return ""
        text = " ".join(t for t in (inline(x.caption, self.wiki(up)), f"<span>{who}</span>" if who else "", f"<small>{inline(x.credit, self.wiki(up))}</small>" if x.credit else "") if t)
        return f'<figure><a href="{up}{big}"><img src="{up}{src}" alt="{esc(self.words(x.caption))}" loading="lazy"></a><figcaption>{text}</figcaption></figure>'

    # ---- brothers, sisters, cousins and everybody else who came down from the same couples
    def branch_tops(self):
        """The people to start from so that every relative who isn't a direct ancestor is on the page once."""
        fam = self.fam
        if fam.home not in fam.people:
            return []
        up = lambda pid: [x for x in fam.people[pid].parents if x in fam.people]
        line, queue = set(), [fam.home]
        while queue:
            pid = queue.pop()
            if pid not in line:
                line.add(pid)
                queue += up(pid)
        self.line, tops = line, set()
        for pid in fam.people:
            here, seen = {pid} - line, {pid}
            while here and not (met := {x for y in here for x in up(y) if x in line}):
                here = {x for y in here for x in up(y)} - seen
                seen |= here
            if here:
                tops |= met
        def under(pid):
            """Does somebody else on the list come further up the same line?"""
            seen, queue = {pid}, up(pid)
            while queue:
                x = queue.pop()
                if x in tops:
                    return True
                if x not in seen:
                    seen.add(x)
                    queue += up(x)
            return False
        tops = [x for x in tops if not under(x)]
        size, couples, used = {}, [], set()
        for x in tops:
            seen, queue = {x}, [x]
            while queue:
                more = [k.id for k in fam.children(queue.pop()) if k.id not in seen]
                seen.update(more)
                queue += more
            size[x] = len(seen)
        for x in sorted(tops, key=lambda x: (-size[x], fam.people[x].sex == "f", x)):
            if x not in used:
                used |= {x} | {q.id for q in fam.partners(x)}
                couples.append(x)
        return couples

    def branch(self, pid, seen, deep=0):
        fam, p = self.fam, self.fam.people[pid]
        years = lambda q: f" <span>{esc(q.years)}</span>" if q.years else ""
        again = pid in seen
        seen.add(pid)
        kids, partners = fam.children(pid), fam.partners(pid)
        shared = lambda q: [k for k in kids if q.id in k.parents]
        one = partners[0] if len(partners) == 1 and len(shared(partners[0])) == len(kids) else None
        name = f'<b id="{esc(pid)}">{self.person_link(p)}</b>{years(p)}' if not again else f'<b>{self.person_link(p)}</b> <a class="up" href="#{quote(pid)}">shown above</a>'
        if one and not again:
            name += f'<div class="with">and {self.person_link(one)}{years(one)}</div>'
        groups = [("", kids)] if one or not partners else [(f'<div class="with">with {self.person_link(q)}{years(q)}</div>', shared(q)) for q in partners]
        if not one and partners:
            groups.append(("", [k for k in kids if not any(q.id in k.parents for q in partners)]))
        below = ""
        if deep == 60 and kids and not again:   # further than any page can nest
            groups, name = [], name + ' <span class="up">and more after them</span>'
        for label, who in groups if not again else []:
            rows = "".join(self.branch(k.id, seen, deep + 1) for k in who)
            below += label + (f"<ul>{rows}</ul>" if rows else "")
        sure = [s for x, s in ((p.father, p.father_sure), (p.mother, p.mother_sure)) if x in fam.people]
        style = max((line_style(s) for s in sure), key=["solid", UNSAID, "dashed", "dotted"].index, default="solid")
        return f'<li class="{style}{" mine" if pid in self.line else ""}">{name}{below}</li>'

    def branches(self):
        seen, rows = set(), ""
        for pid in self.tops:
            names = " and ".join(esc(q.name) for q in [self.fam.people[pid]] + [q for q in self.fam.partners(pid) if q.id in self.line][:1])
            rows += f'<section><h2>From {names}</h2><ul class="branch">{self.branch(pid, seen)}</ul></section>'
        whose = f"{esc(self.home_name)}’s own line is the thick gold one." if self.home_name else "The thick gold line is the one the tree follows."
        self.page("branches", "Branches", f'<div class="sheet"><h1>Branches</h1><p class="lead">Brothers, sisters, cousins and their families. {whose}</p>{rows}</div>', here="branches")

    def people(self):
        rows = ""
        for p in self.by_birth():
            b, d = p.born.year if p.born else "", p.died.year if p.died else ("now" if p.living else "")
            rows += f'<li data-b="{b}" data-d="{d}"><b>{self.person_link(p)}</b> <span>{esc(p.years)}</span> <span class="age"></span><small>{esc(self.relation(p)[0])}</small></li>'
        self.page("people", "People", f"""<div class="sheet"><h1>People</h1>
<form class="find" hidden><label>Name <input id="q" type="search" autocomplete="off"></label><label>Alive in the year <input id="year" type="number" min="1000" max="2999" inputmode="numeric" placeholder="1881"></label><output id="count"></output></form>
<ul class="names">{rows}</ul></div><script src="assets/people.js"></script>""", here="people")

    def photo_list(self):
        seen, out = set(), []
        for p in self.by_birth():
            mine = list(p.photos)
            if p.photo and p.photo not in {x.file for x in mine}:
                from .notes import Photo
                mine.insert(0, Photo(p.photo, p.name))
            for x in mine:
                if x.file not in seen and self.fam.find_photo(x.file):
                    seen.add(x.file)
                    out.append((p, x))
        return out

    def photos(self):
        items = "".join(self.figure(x, who="" if x.caption == p.name else self.person_link(p)) for p, x in self.photo_list())
        self.page("photos", "Photos", f'<div class="sheet"><h1>Photos</h1><div class="wall wide">{items}</div></div>', here="photos")

    def place_list(self):
        places = {}
        for p in self.by_birth():
            for where, what in ((p.born_at, "born"), (p.died_at, "died")):
                if where:
                    # "10 Mill Lane, Thornby" belongs with "Mill Lane, Thornby"
                    places.setdefault(re.sub(r"^\d+\w?\s+|\s*\([^)]*\)$", "", where), []).append((p, what))
        return sorted(places.items(), key=lambda x: (-len(x[1]), x[0]))

    def places(self):
        rows = ""
        for where, who in self.place_list():
            rows += f"<section><h2>{esc(where)}</h2><ul>" + "".join(f"<li>{self.person_link(p)} {what} {esc((p.born if what == 'born' else p.died).short) if (p.born if what == 'born' else p.died) else ''}</li>" for p, what in who) + "</ul></section>"
        self.page("places", "Places", f'<div class="sheet"><h1>Places</h1><div class="places">{rows}</div></div>', here="places")

    def questions(self):
        rows = "".join(f"<section><h2>{self.person_link(p)}</h2><ul class='asks'>{''.join(f'<li>{inline(q, self.wiki(str()))}</li>' for q in p.questions)}</ul></section>" for p in self.by_birth() if p.questions)
        self.page("questions", "Still to find out", f'<div class="sheet"><h1>Still to find out</h1><div class="places">{rows}</div></div>', here="questions")

    def build(self):
        shown = self.by_birth()
        self.pages = {"index", "people"}
        self.tops = self.branch_tops()
        self.pages |= {"branches"} if self.tops else set()
        self.pages |= {"photos"} if self.photo_list() else set()
        self.pages |= {"places"} if self.place_list() else set()
        self.pages |= {"questions"} if any(p.questions for p in shown) else set()
        for name in sorted(self.pages):
            getattr(self, name)()
        for p in shown:
            if self.open_page(p):
                self.person(p)
        with resources.as_file(resources.files("relatively_sure") / "assets") as src:
            shutil.copytree(src, self.out / "assets", dirs_exist_ok=True)
        return len(shown)
