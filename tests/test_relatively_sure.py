import contextlib
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from relatively_sure import dates, gedcom, notes, privacy, relate, site, text
from relatively_sure.__main__ import main

GED = """0 HEAD
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Ada /Finch/
1 SEX F
1 BIRT
2 DATE ABT 1840
2 PLAC Saltmere
1 DEAT Y
1 FAMS @F1@
1 _ODD thing
0 @I2@ INDI
1 NAME Ben /Finch/
1 SEX M
1 BIRT
2 DATE 3 MAR 1865
1 DEAT
2 DATE 1920
1 OCCU Miller
2 DATE 1891
1 FAMC @F1@
0 @F1@ FAM
1 WIFE @I1@
1 CHIL @I2@
0 TRLR
"""


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            main([str(a) for a in args])
        except SystemExit as e:
            code = e.code or 0
    return code, out.getvalue() + err.getvalue()


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "family" / "people").mkdir(parents=True)
        self.family = self.dir / "family"

    def note(self, name, head, body=""):
        (self.family / "people" / f"{name}.md").write_text(f"---\n{head}\n---\n\n{body}\n", encoding="utf-8")

    def config(self, words):
        (self.family / "family.toml").write_text(words, encoding="utf-8")

    def load(self):
        return notes.load(self.family)

    def build(self, *more):
        out = self.dir / "site"
        code, said = run("build", self.family, "--out", out, *more)
        return code, said, out


class Dates(unittest.TestCase):
    def test_the_ways_people_write_dates(self):
        for written, year, month, day, qualifier in (
                ("1861", 1861, 0, 0, ""), ("1861-03-12", 1861, 3, 12, ""), ("12 March 1861", 1861, 3, 12, ""),
                ("ABT 1840", 1840, 0, 0, "about"), ("~1840", 1840, 0, 0, "about"), ("c. 1840", 1840, 0, 0, "about"),
                ("before 1900", 1900, 0, 0, "before"), ("Mar 1861", 1861, 3, 0, ""),
                ("March 12, 1861", 1861, 3, 12, ""), ("12th March 1861", 1861, 3, 12, ""), ("12-Mar-1861", 1861, 3, 12, ""), ("1861?", 1861, 0, 0, "about"),
                ("1861/62", 1861, 0, 0, "about"), ("1860s", 1860, 0, 0, "about"), ("BET 1850 AND 1855", 1850, 0, 0, "about"), ("around 1861", 1861, 0, 0, "about")):
            with self.subTest(written):
                d = dates.parse(written)
                self.assertIsNotNone(d)
                self.assertEqual((d.year, d.month, d.day, d.qualifier), (year, month, day, qualifier))

    def test_what_is_not_a_date(self):
        for written in ("", "unknown", "1861-13-40", "31 February 1900", "John", "44 BC", "12/03/1861"):
            with self.subTest(written):
                self.assertIsNone(dates.parse(written))


class Text(unittest.TestCase):
    def test_html_in_a_note_is_shown_not_run(self):
        out = text.blocks('<script>alert(1)</script>\n\n**<img src=x onerror=alert(1)>**\n\n- <b>x</b>')
        self.assertNotRegex(out, r"<(script|img|b)\b")

    def test_unsafe_links_lose_their_address(self):
        for bad in ("javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,x", "vbscript:x"):
            with self.subTest(bad):
                self.assertNotIn("href", text.inline(f"[go]({bad})"))
        self.assertNotIn('" onclick', text.inline('[go](https://e.org/"onclick=x)'))

    def test_links_with_brackets_in_them(self):
        self.assertIn('href="https://e.org/a_(b)"', text.inline("[go](https://e.org/a_(b))"))


class Notes(Folder):
    def test_facts_keep_their_certainty_and_source(self):
        self.note("a", "name: Ada Finch\nborn: 1840\ndied: 1900", "Story.\n\n## Life\n\n- 1860: Sold (or gave away) the mill (likely; [deed](https://e.org/d_(1)))\n- 1870: Moved (again)\n")
        life = self.load().people["a"].life
        self.assertEqual((life[0].text, life[0].sure, life[0].source), ("Sold (or gave away) the mill", "likely", "[deed](https://e.org/d_(1))"))
        self.assertEqual((life[1].text, life[1].sure), ("Moved (again)", ""))

    def test_a_paragraph_under_the_list_is_story(self):
        with tempfile.TemporaryDirectory() as d:
            note = Path(d) / "ada.md"
            note.write_text("---\nsex: f\n---\nA baker.\n\n## Life\n- 1860: Moved\n  to Saltmere (likely; a letter)\n\n"
                            "- 1861: Sailed (proven; ship list)\n\nShe liked bread.\n", encoding="utf-8")
            p = notes.read_person(note)
        self.assertEqual([(e.text, e.sure) for e in p.life], [("Moved to Saltmere", "likely"), ("Sailed", "proven")])
        self.assertEqual(p.story, "A baker.\n\nShe liked bread.")

    def test_mistakes_are_reported(self):
        self.note("a", "name: Ada\nborn: 1900\nfather: nobody\nmother: b")
        self.note("b", "name: Bea\nborn: 1950\nfather: a")
        said = "\n".join(self.load().problems)
        self.assertIn("nobody", said)
        self.assertGreaterEqual(len(self.load().problems), 2)

    def test_someone_who_is_their_own_ancestor_does_not_hang(self):
        self.note("a", "name: Ada\nfather: b")
        self.note("b", "name: Ben\nfather: a")
        self.assertTrue(self.load().problems)
        self.assertEqual(self.build()[0], 0)

    def test_only_the_page_section_of_a_working_note_is_used(self):
        self.config('page-section = "Page"\n')
        self.note("a", "name: Ada Finch\ndied: 1900", "Private working out.\n\n## Page\n\nA miller.\n\n### Life\n\n- 1880: Bought the mill (proven)\n\n## More working\n\nSecret.")
        self.note("b", "name: Ben Finch\ndied: 1900", "No page yet.")
        code, said, out = self.build()
        self.assertEqual(code, 0, said)
        everything = "".join(p.read_text(encoding="utf-8") for p in out.rglob("*.html"))
        self.assertIn("Bought the mill", everything)
        for hidden in ("working out", "Secret", "Ben Finch", "No page yet"):
            self.assertNotIn(hidden, everything)


    def test_what_cannot_be_read_is_said(self):
        self.note("a", "name: Ada\nborn: 12/03/1861\nmom: b\nprivat: yes")
        (self.family / "people" / "b.md").write_text("---\nname: Bea\nborn: 1840\n\nNo closing line.", encoding="utf-8")
        (self.family / "people" / "c.md").write_bytes("---\nname: Zo\u00e9 Vale\ndied: 1900\n---\n".encode("cp1252"))
        fam = self.load()
        said = "\n".join(fam.problems)
        for words in ("12/03/1861", "Did you mean 'mother'", "Did you mean 'private'", "b: the part between", "c: is not saved as UTF-8"):
            self.assertIn(words, said)
        self.assertTrue(fam.people["a"].private)
        self.assertEqual(fam.people["c"].name, "Zo\u00e9 Vale")

    def test_notes_written_in_obsidian(self):
        self.note("Old Harwin", "name: Old Harwin\ndied: 1900")
        self.note("a", 'name: Ada\ndied: 1920\nfather: "[[people/Old Harwin|Old]]"', "Went to [[Manitoba]]. %%ring Bob on 555 0101%% <!-- secret -->_Done_.\n\n## Photos\n\n![[p.jpg|Her clock]]")
        fam = self.load()
        self.assertEqual(fam.people["a"].father, "Old Harwin")
        self.assertEqual((fam.people["a"].photos[0].file, fam.people["a"].photos[0].caption), ("p.jpg", "Her clock"))
        for more in ((), ("--public",)):
            out = self.dir / ("o" + "".join(more))
            run("build", self.family, "--out", out, *more)
            page = (out / "person" / "a.html").read_text(encoding="utf-8")
            self.assertIn("Went to Manitoba.", page)
            self.assertIn("<em>Done</em>", page)
            self.assertNotRegex(page, "555|secret|%%")

    def test_a_child_together_is_not_a_wedding(self):
        self.note("m", "name: Mara Vale\ndied: 1900\nsex: f", "She never married.")
        self.note("d", "name: Lord Bad\ndied: 1900\nsex: m")
        self.note("w", "name: Wynn Bad\ndied: 1900\nsex: f\nmarried: d")
        self.note("k", "name: Kit\ndied: 1950\nmother: m\nfather: d\nfather-sure: possible")
        out = self.build()[2]
        page = lambda n: (out / "person" / f"{n}.html").read_text(encoding="utf-8")
        self.assertIn("<dt>Child with</dt>", page("m"))
        self.assertNotIn("<dt>Married</dt>", page("m"))
        self.assertIn("<dt>Married</dt>", page("w"))

    def test_a_link_nobody_rated_is_not_drawn_as_proven(self):
        self.note("m", "name: Mara\nborn: 1850\ndied: 1900")
        self.note("k", "name: Kit\nborn: 1880\ndied: 1950\nmother: m")
        page = (self.build()[2] / "index.html").read_text(encoding="utf-8")
        self.assertIn('"sm":"unsaid"', page)
        self.assertIn("not rated yet", page)
        self.assertNotIn("on record</span>", page)

    def test_a_mistake_in_the_settings_is_named(self):
        self.note("a", "name: Ada\ndied: 1900")
        self.config("title = Our family\n")
        code, said, _ = self.build()
        self.assertIn("family.toml has a mistake", str(code) + said)
        self.config('home = "nobody"\n')
        code, said, out = self.build()
        self.assertEqual(code, 0, said)
        self.assertIn('"home":"a"', (out / "index.html").read_text(encoding="utf-8"))

    def test_a_photo_that_will_not_open_is_left_out(self):
        (self.family / "photos").mkdir()
        (self.family / "photos" / "x.heic").write_bytes(b"not a picture we know")
        self.note("a", "name: Ada\ndied: 1900\nphoto: x.heic")
        code, said, _ = self.build()
        self.assertEqual(code, 0, said)
        self.assertIn("cannot be opened", said)


class Related(Folder):
    def test_words(self):
        for name, sex, father, mother in (("g", "m", "", ""), ("h", "f", "", ""), ("a", "m", "g", "h"), ("b", "f", "g", "h"), ("x", "f", "a", ""), ("c", "m", "", "b"),
                                          ("c2", "f", "c", ""), ("k", "f", "g", "z"), ("z", "f", "", "")):
            self.note(name, f"name: {name}\nsex: {sex}\ndied: 1900" + (f"\nfather: {father}" if father else "") + (f"\nmother: {mother}" if mother else ""))
        fam = self.load()
        for who, words in (("g", "grandfather"), ("a", "father"), ("b", "aunt"), ("c", "first cousin"), ("c2", "first cousin once removed"), ("k", "half-aunt"), ("x", "")):
            with self.subTest(who):
                self.assertEqual(relate.describe(fam, who, "x")[0], words)

    def test_a_half_brothers_children_are_nieces_and_nephews(self):
        for name, sex, more in (("dad", "m", "married: [one, two]"), ("one", "f", ""), ("two", "f", ""), ("me", "m", "father: dad\nmother: two"),
                                ("half", "m", "father: dad\nmother: one"), ("kid", "f", "father: half")):
            self.note(name, f"name: {name}\nsex: {sex}\n{more}")
        fam = self.load()
        for who, words in (("half", "half-brother"), ("kid", "niece"), ("one", "father's first wife"), ("two", "mother")):
            with self.subTest(who):
                self.assertEqual(relate.describe(fam, who, "me")[0], words)


class Gedcom(Folder):
    def test_there_and_back(self):
        source = self.dir / "in.ged"
        source.write_text(GED, encoding="utf-8")
        people, lost = gedcom.import_file(source, self.dir / "new")
        self.assertEqual((people, lost), (2, {"_ODD": 1}))
        fam = notes.load(self.dir / "new")
        self.assertEqual(fam.problems, [])
        ben = next(p for p in fam.people.values() if p.name == "Ben Finch")
        ada = fam.people[ben.mother]
        self.assertEqual((ben.born.iso(), str(ada.born), ada.living, ben.life[0].when.year), ("1865-03-03", "about 1840", False, 1891))
        again = self.dir / "out.ged"
        again.write_text(gedcom.export(fam), encoding="utf-8")
        gedcom.import_file(again, self.dir / "third")
        third = notes.load(self.dir / "third")
        pick = lambda f: sorted((p.name, p.sex, str(p.born), str(p.died), p.living, f.people[p.mother].name if p.mother else "") for p in f.people.values())
        self.assertEqual(pick(fam), pick(third))

    def test_what_other_programs_say_about_the_living(self):
        person = lambda i, extra: f"0 @P{i}@ INDI\n1 NAME P{i} /Vale/\n1 BIRT\n2 DATE 1985\n{extra}"
        source = self.dir / "in.ged"
        source.write_text("0 HEAD\n" + person(1, "1 DEAT\n") + person(2, "1 DEAT\n2 DATE Living\n") + person(3, "1 DEAT Y\n") + person(4, "1 DEAT Y\n1 RESN confidential\n") + person(5, "1 DEAT Y\n1 _PRIV Y\n") + "0 TRLR\n", encoding="utf-8")
        gedcom.import_file(source, self.dir / "new")
        got = {p.name[:2]: (p.living, p.private) for p in notes.load(self.dir / "new").people.values()}
        self.assertEqual(got, {"P1": (True, False), "P2": (True, False), "P3": (False, False), "P4": (False, True), "P5": (False, True)})

    def test_sources_come_over_and_the_rest_is_listed(self):
        source = self.dir / "in.ged"
        source.write_text(GED.replace("1 DEAT\n2 DATE 1920\n", "1 DEAT\n2 DATE 1920\n2 CAUS Fever\n2 SOUR @S1@\n3 PAGE 44\n2 WWWW odd\n1 NAME Benny /Finch/\n").replace("0 TRLR", "0 @S1@ SOUR\n1 TITL Parish (old) register\n0 TRLR"), encoding="utf-8")
        _, lost = gedcom.import_file(source, self.dir / "new")
        self.assertEqual(lost, {"_ODD": 1, "DEAT WWWW": 1, "second NAME": 1})
        ben = next(p for p in notes.load(self.dir / "new").people.values() if p.name == "Ben Finch")
        died = next(e for e in ben.life if e.text.startswith("Died"))
        self.assertEqual((died.when.year, died.text, died.sure, died.source), (1920, "Died. Cause: Fever", "on record", "Parish [old] register, 44"))

    def test_never_writes_over_a_file(self):
        self.note("a", "name: Ada\ndied: 1900")
        (self.dir / "x.ged").write_text("mine")
        code, _ = run("export", self.family, self.dir / "x.ged")
        self.assertTrue(code)
        self.assertEqual((self.dir / "x.ged").read_text(), "mine")

    def test_never_writes_over_notes(self):
        source = self.dir / "in.ged"
        source.write_text(GED, encoding="utf-8")
        self.note("mine", "name: Mine")
        with self.assertRaises(SystemExit):
            gedcom.import_file(source, self.family)
        self.assertEqual([p.name for p in (self.family / "people").iterdir()], ["mine.md"])


class Public(Folder):
    def setUp(self):
        super().setUp()
        self.note("old", "name: Ada Finch\nborn: 1840\ndied: 1900\nsex: f", "A miller.")
        self.note("mid", "name: Quilla Marsh\nborn: 1960\nmother: old\nborn-at: Hidden Lane")
        self.note("priv", "name: Orlan Teal\nborn: 1850\ndied: 1890\nprivate: yes\nmother: old", "Not for others.")

    def test_living_and_private_people_are_nowhere_in_it(self):
        code, said, out = self.build("--public")
        self.assertEqual(code, 0, said)
        everything = "".join(str(p) + p.read_text(encoding="utf-8", errors="replace") for p in out.rglob("*") if p.is_file())
        self.assertIn("Ada Finch", everything)
        for hidden in ("Quilla", "Orlan", "Hidden Lane", "Not for others", "1960"):
            self.assertNotIn(hidden, everything)

    def test_a_name_in_somebody_elses_story_stops_the_build(self):
        self.note("old", "name: Ada Finch\nborn: 1840\ndied: 1900", "Her granddaughter Quilla Marsh has the clock.")
        code, said, out = self.build("--public")
        self.assertTrue(code)
        self.assertIn("Quilla Marsh", said)
        self.assertFalse((out / "index.html").exists())

    def test_a_first_name_alone_is_pointed_out(self):
        self.note("old", "name: Ada Finch\nborn: 1840\ndied: 1900", "Quilla has the clock.")
        code, said, out = self.build("--public")
        self.assertEqual(code, 0, said)
        self.assertRegex(said, r"look: 'quilla' .*person/old\.html")

    def test_a_link_to_a_living_person_is_not_a_name(self):
        self.note("old", "name: Ada Finch\nborn: 1840\ndied: 1900", "[[mid|Quilla]] has the clock.")
        code, said, out = self.build("--public")
        self.assertEqual(code, 0, said)
        self.assertIn("a relative has the clock", (out / "person" / "old.html").read_text(encoding="utf-8"))

    def test_the_ways_a_name_slips_out(self):
        living = lambda name, more="": f"name: {name}\nborn: 1980{more}"
        for who, story in (
                (living("Quilla Marsh"), "Clock went to _Quilla Marsh_."),
                (living("Quilla Marsh"), "Clock went to Quilla **Marsh**."),
                (living("Quilla Marsh"), "Clock went to QUILLA\nMARSH."),
                (living("Ada Jane Marsh"), "Her heir Ada Marsh has it."),
                (living("Ada Jane Marsh"), "Her heir A. J. Marsh has it."),
                (living("Ada Marsh"), "Heirs: Marsh, Ada (1980)."),
                (living("Ada O'Neill"), "Clock went to Ada O\u2019Neill."),
                (living("Zo\u00e9 Marsh"), "Clock went to Zoe\u0301 Marsh."),
                (living("Zo\u00e9 Marsh"), "Clock went to Zoe Marsh."),
                (living("\u738b\u5c0f\u660e"), "\u949f\u7ed9\u4e86\u738b\u5c0f\u660e\u3002"),
                (living("Quilla Marsh"), "See [her page](https://e.org/quilla.marsh)."),
                (living("Quilla Marsh"), "See [her page](https://e.org/Quilla%20Marsh)."),
                (living("Eleanor Marsh", "\nknown-as: Nell"), "Clock went to Nell Marsh."),
                (living("Quilla Marsh", "\npartner: Rob Teal"), "Clock went to Quilla Teal.")):
            with self.subTest(story):
                self.note("mid", who)
                self.note("Rob Teal", "name: Rob Teal\nborn: 1979")
                self.note("old", "name: Ada Finch\nborn: 1840\ndied: 1900", story)
                code, said, out = self.build("--public")
                self.assertIn("mid.md", said)
                self.assertTrue(code)
                self.assertFalse((out / "index.html").exists())
                code, said = run("export", self.family, self.dir / "o.ged")
                if "e.org" not in story and "**" not in story:
                    self.assertTrue(code, "export")
                    self.assertFalse((self.dir / "o.ged").exists())
                (self.dir / "o.ged").unlink(missing_ok=True)

    def test_people_left_off_the_site_are_looked_for_as_well(self):
        self.config('page-section = "Page"\n')
        self.note("old", "name: Ada Finch\nborn: 1840\ndied: 1900", "## Page\n\nClock went to Quilla Marsh.")
        code, said, _ = self.build("--public")
        self.assertTrue(code)
        self.config('skip = ["mid"]\n')
        self.note("old", "name: Ada Finch\nborn: 1840\ndied: 1900", "Clock went to Quilla Marsh.")
        self.assertTrue(self.build("--public")[0])

    def test_a_link_to_somebody_left_off_does_not_name_them(self):
        self.config('skip = ["mid"]\n')
        self.note("old", "name: Ada Finch\nborn: 1840\ndied: 1900", "Clock went to [[mid|our Quilla]].")
        code, said, out = self.build("--public")
        self.assertEqual(code, 0, said)
        self.assertIn("Clock went to a relative", (out / "person" / "old.html").read_text(encoding="utf-8"))

    def test_private_unless_clearly_not(self):
        for said in ("yes # keep off", "y", "on", "x", "Yes.", "TRUE", "please"):
            self.note("priv", f"name: Orlan Teal\ndied: 1890\nprivate: {said}")
            self.assertTrue(self.load().people["priv"].private, said)
        for line in ("private:yes", "private:\n  - yes", "Private : yes"):
            self.note("priv", f"name: Orlan Teal\ndied: 1890\n{line}")
            self.assertTrue(self.load().people["priv"].private, line)
        for said in ("no", "false", "", "No # fine now"):
            self.note("priv", f"name: Orlan Teal\ndied: 1890\nprivate: {said}")
            self.assertFalse(self.load().people["priv"].private, said)

    def test_living_unless_clearly_not(self):
        for head in ("born: 1980\ndied: ?", "born: 1980\ndied: unknown", "born: after 1910", "born: between 1910 and 1990", "born: 1980\ndied: no", "born: 1980\ndied: 12/03/2001"):
            self.note("who", f"name: Unity Vale\n{head}")
            self.assertTrue(self.load().people["who"].living, head)
        for head in ("born: 1840\ndied: ?", "died: yes", "born: before 1900", "died: 2001"):
            self.note("who", f"name: Unity Vale\n{head}")
            self.assertFalse(self.load().people["who"].living, head)

    def test_a_short_file_name_does_not_block_everything(self):
        self.note("john", "name: John Marsh\nborn: 1980")
        self.note("j2", "name: John Finch\nborn: 1840\ndied: 1900", "[[john]] has the clock.\n\n## Photos\n\n![[[john|Johnny]] with it](x.jpg)")
        (self.family / "photos").mkdir()
        from PIL import Image
        Image.new("RGB", (9, 9)).save(self.family / "photos" / "x.jpg")
        code, said, out = self.build("--public")
        self.assertEqual(code, 0, said)
        page = (out / "person" / "j2.html").read_text(encoding="utf-8")
        self.assertIn("a relative with it", page)
        self.assertNotIn("Johnny", page)

    def test_a_shared_photo_is_pointed_out(self):
        self.note("mid", "name: Quilla Marsh\nborn: 1980\nphoto: x.jpg")
        self.note("old", "name: Ada Finch\ndied: 1900\nphoto: x.jpg")
        (self.family / "photos").mkdir()
        from PIL import Image
        Image.new("RGB", (9, 9)).save(self.family / "photos" / "x.jpg")
        self.assertIn("x.jpg", self.build("--public")[1])

    def test_the_two_sites_never_share_a_folder(self):
        self.assertEqual(self.build()[0], 0)
        code, _, out = self.build("--public")
        self.assertIn("family site", str(code))
        self.assertTrue((out / "person" / "mid.html").exists())

    def test_export_hides_them_too(self):
        run("export", self.family, self.dir / "o.ged")
        out = (self.dir / "o.ged").read_text(encoding="utf-8")
        self.assertIn("Ada", out)
        self.assertNotRegex(out, "Quilla|Orlan|1960")

    def test_unknown_dates_count_as_living(self):
        self.note("who", "name: Unity Vale")
        self.assertTrue(self.load().people["who"].living)


class Branches(Folder):
    def setUp(self):
        super().setUp()
        for name, more in (("Gran", "born: 1900\ndied: 1980"), ("Pa", "born: 1930\ndied: 1999\nmother: gran\nmother-sure: proven\nmarried: [ida, joan]"), ("Ida", "died: 1955"), ("Joan", "died: 2001"),
                           ("Me", "died: 2020\nfather: pa\nmother: joan\nfather-sure: proven\nmother-sure: possible"), ("Half", "died: 2019\nfather: pa\nmother: ida\non-tree: yes"),
                           ("Kit", "living: yes\nfather: half\nfather-sure: likely"), ("Aunt", "died: 1990\nmother: gran"), ("Stranger", "died: 1950")):
            self.note(name.lower(), f"name: {name}\n{more}")
        self.config('home = "me"\n')

    def page(self, *more):
        code, said, out = self.build(*more)
        self.assertEqual(code, 0, said)
        return (out / "branches.html").read_text(encoding="utf-8")

    def test_everyone_coming_down_is_there_once(self):
        page = self.page()
        for name in ("Gran", "Pa", "Ida", "Joan", "Me", "Half", "Kit", "Aunt"):
            with self.subTest(name):
                self.assertEqual(page.count(f">{name}</a>"), 1)
        self.assertNotIn("Stranger", page)
        self.assertLess(page.index(">Ida<"), page.index(">Half<"))
        self.assertLess(page.index(">Half<"), page.index(">Joan<"))
        self.assertLess(page.index(">Joan<"), page.index(">Me<"))
        self.assertRegex(page, r'<li class="dashed"><b id="kit">')
        self.assertRegex(page, r'<li class="dotted mine"><b id="me">')   # the weaker of the two links

    def test_the_living_are_hidden_on_it(self):
        page = self.page("--public")
        self.assertIn(">Half</a>", page)
        self.assertNotRegex(page, r"(?i)\bkit\b")
        # somebody hidden with people after them keeps a nameless place
        self.note("half", "name: Half\ndied: 2000\nprivate: yes\nfather: pa\nmother: ida")
        self.note("kit", "name: Kit\ndied: 2020\nfather: half")
        page = self.page("--public")
        self.assertIn(">Kit</a>", page)
        self.assertNotRegex(page, r"(?i)\bhalf\b")
        self.assertIn("Not shown", page)

    def test_no_page_when_there_is_nobody_for_it(self):
        for name in ("half", "kit", "aunt"):
            (self.family / "people" / f"{name}.md").unlink()
        code, said, out = self.build()
        self.assertEqual(code, 0, said)
        self.assertFalse((out / "branches.html").exists())
        self.assertNotIn("branches.html", (out / "index.html").read_text(encoding="utf-8"))

    def test_cousins_who_married_are_not_written_out_twice(self):
        self.note("cousin", "name: Cousin\ndied: 2000\nmother: aunt\nmarried: half")
        self.note("both", "name: Both\ndied: 2020\nfather: half\nmother: cousin")
        self.assertEqual(self.page().count("shown above"), 1)


class Terminal(Folder):
    def test_a_terminal_without_the_letters_does_not_stop_it(self):
        self.note("olga", "name: Ольга Иванова\ndied: 1900\nmother: Анна")
        done = subprocess.run([sys.executable, "-m", "relatively_sure", "check", str(self.family)], capture_output=True, env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"})
        self.assertIn(b"there is no note with that name", done.stdout)
        self.assertNotIn(b"Traceback", done.stderr)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found, self.open = [], []

    def handle_starttag(self, tag, attrs):
        self.found += [(tag, k, v) for k, v in attrs if k in ("href", "src")]


class Pages(Folder):
    def setUp(self):
        super().setUp()
        self.demo = self.dir / "demo"
        run("demo", self.demo)

    def test_demo_is_whole(self):
        code, said = run("check", self.demo)
        self.assertEqual(code, 0, said)
        out = self.dir / "out"
        code, said = run("build", self.demo, "--out", out)
        self.assertEqual(code, 0, said)
        pages = list(out.rglob("*.html"))
        self.assertGreater(len(pages), 30)
        for page in pages:
            seen = Links()
            seen.feed(page.read_text(encoding="utf-8"))
            for tag, key, value in seen.found:
                if key == "src" or tag == "link":
                    self.assertNotRegex(value, r"^(\w+:|//)", f"{page.name} loads something from outside")
                if not re.match(r"https?:", value):
                    where = value.split("#")[0]
                    self.assertTrue(not where or (page.parent / where).resolve().is_file(), f"{page.name} points at {value}")
        self.assertIn("Walter", (out / "branches.html").read_text(encoding="utf-8"))
        self.assertNotRegex((out / "assets" / "style.css").read_text(encoding="utf-8"), r"url\([\"']?(https?:|//)")

    def test_names_cannot_break_out_of_the_page(self):
        self.note("a", 'name: </script><script>alert(1)</script>\ndied: 1900')
        code, said, out = self.build()
        self.assertEqual(code, 0, said)
        for page in out.rglob("*.html"):
            self.assertNotIn("<script>alert", page.read_text(encoding="utf-8"))

    def test_never_replaces_a_folder_it_did_not_make(self):
        self.note("a", "name: Ada\ndied: 1900")
        (self.dir / "site").mkdir()
        (self.dir / "site" / "thesis.doc").write_text("mine")
        code, said, out = self.build()
        self.assertTrue(code)
        self.assertEqual([p.name for p in out.iterdir()], ["thesis.doc"])

    def test_rebuilding_leaves_other_peoples_files_alone(self):
        self.note("a", "name: Ada\ndied: 1900")
        (self.dir / "site" / ".git").mkdir(parents=True)
        for name in (".git/HEAD", "CNAME", ".nojekyll"):
            (self.dir / "site" / name).write_text("keep")
        for _ in range(2):
            code, said, out = self.build()
            self.assertEqual(code, 0, said)
        for name in (".git/HEAD", "CNAME", ".nojekyll"):
            self.assertEqual((out / name).read_text(), "keep")

    def test_old_pages_go_when_a_note_goes(self):
        self.note("a", "name: Ada\ndied: 1900")
        self.note("b", "name: Ben\ndied: 1900")
        out = self.build()[2]
        self.assertTrue((out / "person" / "b.html").exists())
        (self.family / "people" / "b.md").unlink()
        self.build()
        self.assertFalse((out / "person" / "b.html").exists())
        self.assertTrue((out / "person" / "a.html").exists())

    def test_photos_lose_their_hidden_details(self):
        from PIL import Image
        (self.family / "photos").mkdir()
        im, exif = Image.new("RGB", (40, 30), "red"), Image.Exif()
        exif[0x010E] = "SECRETPLACE"
        im.save(self.family / "photos" / "p.jpg", exif=exif)
        self.assertIn(b"SECRETPLACE", (self.family / "photos" / "p.jpg").read_bytes())
        self.note("a", "name: Ada\ndied: 1900\nphoto: p.jpg")
        out = self.build()[2]
        made = list((out / "img").iterdir())
        self.assertTrue(made)
        for p in made:
            self.assertNotIn(b"SECRETPLACE", p.read_bytes())


if __name__ == "__main__":
    unittest.main()
