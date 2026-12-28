# Relatively Sure

Turn a folder of notes into a family history website that shows how sure you are of every link.

![The tree page: a wide photograph with the family name on it, and coloured threads running down from the oldest ancestors to one person](docs/tree.jpg)

Each line of ancestors is a thread. Solid means it is on record. Dashed means likely. Dotted means possible. A thin line means nobody has said yet. Most family trees draw a guess and a birth certificate the same way, and that is how wrong grandfathers spread.

## Try it

You need Python 3.11 or newer, and either [pipx](https://pipx.pypa.io) or [uv](https://docs.astral.sh/uv/).

```sh
pipx install git+https://github.com/surfnterd/relatively-sure
# or: uv tool install git+https://github.com/surfnterd/relatively-sure

relatively demo my-family
relatively serve my-family
```

Open http://127.0.0.1:8080. The family you see is invented. Change a note, reload the page, and it is there.

Got a tree somewhere else already? Export it as GEDCOM and bring it in:

```sh
relatively import tree.ged our-family
```

It writes one note per person and lists everything it could not carry over. Parent links come in as "not rated yet", because the file does not say how anybody knew.

## What you write

One plain text file per person:

```markdown
---
name: Ellen Harwin
born: 1890-02-11
father: john-harwin-1861
mother: hannah-larter-1866
parents-sure: proven
---

She answered an advertisement for a farm cook in Manitoba and stayed fifty six years.

## Life

- 1912-04-20: Sailed from Liverpool for Saint John (proven; passenger list)
- 1919: Running her own boarding house in Brandon (very likely; town directory)

## Still to find out

- Why a directory calls her Mrs when no marriage has turned up.
```

<img src="docs/person.jpg" alt="Ellen's page: her story, a dated life with the source of each fact, her family, and the line from her parents through her brother Walter down to Nell" width="640">

You get:

- a tree that fits a phone without sideways scrolling, and can start from anybody
- a page of branches: brothers, sisters, cousins and their families, coming down from the couple you share
- a page for each person, with the source beside each fact
- everyone alive in a given year, all the photos, and everybody by where they were born and died
- one list of everything you still want to find out
- the words for how two people are related, worked out for you

<img src="docs/branches.jpg" alt="The Branches page: two couples, with everybody who came after them listed underneath and Nell's own line marked in thick gold" width="520">

The notes stay yours. They open in any editor, and they work well as an [Obsidian](https://obsidian.md) folder. The whole format is in [docs/format.md](docs/format.md).

<img src="docs/phone.jpg" alt="The same tree on a phone" width="260">

## Putting it online

`relatively build my-family` writes ordinary web pages into a folder called `site`, wherever you ran it. Any web host will do. There is no database, nothing to keep running, and the pages load nothing from anybody else.

That site has everyone on it, living people included, so keep it behind a login or at home.

For a site anyone can see:

```sh
relatively build my-family --public
```

That one goes in `site-public`. Everyone living, and everyone you marked `private`, becomes "Living person" or "Not shown" with no page, no dates and no photo. They keep their place in the line, so a reader can tell that somebody is there.

Then it searches the finished pages for the names of everyone it hid, and for people whose notes you left off the site. It knows about missing middle names, married names, nicknames you wrote in `known-as`, surname first, middle initials and accents. If it finds a full name it stops and says where. "Mary" or "M. Marsh" could be anybody, so for those it prints a line starting `look:` and leaves it to you. A surname by itself it says nothing about.

It cannot recognise a face in a photo, "the doctor's youngest", or a nickname you never wrote down. Read the site through before you share it.

Photos have their hidden details, such as where they were taken, removed in both.

## What it does not do

The threaded tree shows ancestors, and brothers and sisters where you ask for them. Everyone else is on the Branches page, as a list. The pages are in English only. It has no accounts, and relatives cannot add things through the website. It does not search records, match DNA or recognise faces. [Gramps Web](https://www.grampsweb.org) does several of those, and is the better choice if a group of you will be editing at once.

GEDCOM export carries people, dates, places, family links and notes. How sure you are of a parent has no place in that format, so it is lost.

## Commands

| | |
|---|---|
| `relatively demo FOLDER` | start with the invented family |
| `relatively serve FOLDER` | see it on this computer while you write |
| `relatively check FOLDER` | find mistakes, such as a mother born after her child |
| `relatively build FOLDER` | make the website, in `site` unless you add `--out SOMEWHERE` |
| `relatively build FOLDER --public` | make one that hides the living, in `site-public` |
| `relatively import FILE.ged FOLDER` | bring a tree in |
| `relatively export FOLDER FILE.ged` | take it out, with living people hidden unless you add `--everyone` |

## Working on it

```sh
git clone https://github.com/surfnterd/relatively-sure && cd relatively-sure
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
python -m unittest discover -s tests
```

## Credits

The demo photographs are by Peter Henry Emerson, 1886, from the [Cleveland Museum of Art](https://www.clevelandart.org), released under CC0. The type is [Vollkorn](http://vollkorn-typeface.com) and [Alegreya Sans](https://github.com/huertatipografica/Alegreya-Sans), both under the SIL Open Font License. The code is under the [MIT licence](LICENSE).
