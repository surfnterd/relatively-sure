# How to write the notes

One Markdown file per person, in a folder called `people`. The file name is the person's id, and it is what other notes use to point at them. `walter-harwin-1894.md` is a good habit: names repeat in families, and a birth year keeps them apart.

```markdown
---
name: Walter Harwin
sex: m
born: 1894-06-21
born-at: Staithe Row, Saltmere
died: 1971-10-30
died-at: Saltmere
father: john-harwin-1861
mother: hannah-larter-1866
parents-sure: proven
married: edith-rix-1897
photo: wherry-under-sail.jpg
---

Skipper of the Halcyon at twenty two. This opening text is the story at the top of the page.

## Life

- 1916: Exempted from the army to carry coal and flour (very likely; tribunal list)
- 1920-04-05: Married Edith Rix (proven; [parish register](https://example.org/register))

## Still to find out

- What became of the Halcyon.

## Photos

![A wherry like the Halcyon](wherry-under-sail.jpg "Peter Henry Emerson, 1886")
```

Only `name` is needed. Add the rest as you find it.

## The top of the note

| Field | What it does |
|---|---|
| `name` | Full name. `title` works too. |
| `known-as` | The name people used. The person the tree starts from is shown by this. |
| `sex` | `m` or `f`. Used for words like "great-aunt". Leave it out and the words stay neutral. |
| `born`, `died` | See dates, below. `died: yes` if you know only that they have died. |
| `born-at`, `died-at` | Places. "10 Mill Lane, Saltmere" is grouped with "Mill Lane, Saltmere". |
| `father`, `mother` | The file name of their note, without `.md`. `[[obsidian links]]` work too. |
| `father-sure`, `mother-sure` | How sure you are of that link. `parents-sure` sets both. |
| `married` | Husband or wife. One note, or a list in order, first marriage first: `[edith-rix-1897, ann-sago-1842]`. |
| `partner` | The same, for a couple who did not marry, or if you don't know that they did. |
| `photo` | A file in your `photos` folder. |
| `photo-crop` | The part to use, as left, top, right and bottom percentages: `24 8 64 30`. |
| `photo-focus` | Which part to keep in view: `50% 20%`. |
| `on-tree` | `yes` shows them on the tree beside their brother or sister. It works for the person the tree starts from and for any ancestor. Everybody else is on the Branches page without asking. |
| `living` | `yes` or `no`, if the dates don't settle it. |
| `private` | `yes` leaves them out of the public site. Anything other than a clear `no` counts as yes. |

Only one side needs to name the other for a couple to appear on both pages. `relatively check` points out field names it doesn't know, such as `mum` for `mother`.

## Dates

These all work: `1861`, `1861-03`, `1861-03-12`, `12 March 1861`, `March 12, 1861`, `about 1861`, `1861?`, `before 1861`, `after 1861`, `1860s`, `1861/62` and `1850-1855`. Decades and ranges are shown as about their first year.

`12/03/1861` is refused, because it means March in one country and December in another. `relatively check` lists every date it could not read.

## How sure you are

Each fact in `Life` can end with brackets holding how sure you are, then a semicolon, then where it came from. The words choose how the line is drawn, on the tree and beside the fact.

| Line | Words |
|---|---|
| solid | `proven`, `on record` |
| dashed | `very likely`, `likely` |
| dotted | `possible`, `family story`, `disputed` |
| thin | nothing said yet |

The thin line is there on purpose. A link nobody has rated should not look like a proven one.

## The settings file

`family.toml` sits next to the `people` folder.

| Setting | What it does |
|---|---|
| `title`, `intro` | The heading of the site and a line under it. |
| `home` | The note the tree starts from. |
| `hero`, `hero-caption`, `hero-focus` | The wide picture at the top. |
| `hero-text` | `light` or `dark` puts the title on the picture. |
| `people`, `photos` | Folders to read, if yours live somewhere else. |
| `only`, `skip` | Lists of note names to use, or to leave out. |
| `page-section` | See the next part. |
| `public-home` | Who the public tree starts from. Handy when the usual person is living and would show as "Living person". |
| `allow-names` | Names the public check should let through, for a dead ancestor who shares a full name with somebody living. |

## Using notes you already have

If your research notes are long and messy, keep them that way. Set `page-section = "Page"` and only the part of each note under a heading called `## Page` goes on the site, with `### Life`, `### Still to find out` and `### Photos` inside it. A note without that heading is left out altogether, and the public check still looks for that person's name.

From Obsidian, `[[links]]`, `![[photo.jpg|caption]]`, callouts, comments and tags in the front matter are all understood. Comments never reach the site. Plugins such as Dataview are not run.

## Who counts as living

Anyone with no death recorded, unless they were born more than 110 years ago or you say `living: no`. If there is no birth date either, they count as living. `died: ?` counts as living too. The public site hides more than it needs to rather than less.
