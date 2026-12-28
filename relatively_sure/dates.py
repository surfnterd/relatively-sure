"""Family history dates: often a year, sometimes 'about', sometimes a full day."""
import re
from dataclasses import dataclass

MONTHS = "January February March April May June July August September October November December".split()
_ABBR = {m[:3].lower(): i for i, m in enumerate(MONTHS, 1)}
_WORDS = {
    "~": "about", "c": "about", "c.": "about", "ca": "about", "ca.": "about", "circa": "about",
    "abt": "about", "abt.": "about", "about": "about", "est": "about", "est.": "about", "cal": "about", "around": "about", "approx": "about", "approx.": "about",
    "bef": "before", "bef.": "before", "before": "before", "<": "before",
    "aft": "after", "aft.": "after", "after": "after", ">": "after",
}


@dataclass(frozen=True)
class Date:
    year: int
    month: int = 0
    day: int = 0
    qualifier: str = ""   # "", "about", "before", "after"
    until: int = 0        # the last year of a range such as 1850-1855

    @property
    def latest(self):
        """The latest year this could be."""
        return 9999 if self.qualifier == "after" else max(self.year, self.until) + (5 if self.qualifier == "about" else 0)

    def __str__(self):
        text = " ".join(str(p) for p in (self.day or "", MONTHS[self.month - 1] if self.month else "", self.year) if p)
        return f"{self.qualifier} {text}".strip()

    @property
    def day_month(self):
        return " ".join(str(p) for p in (self.day or "", MONTHS[self.month - 1]) if p) if self.month else ""

    @property
    def short(self):
        return f"{self.qualifier} {self.year}".strip()

    @property
    def key(self):
        return (self.year, self.month, self.day)

    def gedcom(self):
        q = {"about": "ABT", "before": "BEF", "after": "AFT"}.get(self.qualifier, "")
        parts = [q, f"{self.day}" if self.day else "", MONTHS[self.month - 1][:3].upper() if self.month else "", f"{self.year}"]
        return " ".join(p for p in parts if p)

    def iso(self):
        text = f"{self.year:04d}" + (f"-{self.month:02d}" if self.month else "") + (f"-{self.day:02d}" if self.day else "")
        return f"{self.qualifier} {text}".strip()


def _month(word):
    word = word.lower()
    n = _ABBR.get(word[:3], 0)
    return n if n and (MONTHS[n - 1].lower().startswith(word) or word == "sept") else 0


def _valid(y, m, d):
    if not 1 <= y <= 2999 or not 0 <= m <= 12 or (d and not m):
        return False
    if d:
        longest = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
        return 1 <= d <= longest
    return True


def parse(value):
    """Return a Date, or None when the text holds no date we understand."""
    text = str(value or "").strip().strip("\"'").strip()
    if not text:
        return None
    qualifier = ""
    if text[0] in "~<>":
        qualifier, text = _WORDS[text[0]], text[1:].strip()
    else:
        first, _, rest = text.partition(" ")
        if first.lower() in _WORDS and rest:
            qualifier, text = _WORDS[first.lower()], rest.strip()
        elif (m := re.fullmatch(r"c\.?\s?(\d{3,4})", text, re.I)):
            qualifier, text = "about", m[1]
        elif first.upper() in ("BET", "BETWEEN", "FROM"):
            found = [int(y) for y in re.findall(r"\b(\d{4})\b", rest)]
            open_end = first.upper() == "FROM" and len(found) < 2
            return Date(found[0], qualifier="about", until=9999 if open_end else max(found)) if found else None
    text = re.sub(r"\b(\d{1,2})(st|nd|rd|th)\b", r"\1", text, flags=re.I).replace(" of ", " ")
    if m := re.fullmatch(r"(\d{3,4})\s*\?", text):
        return Date(int(m[1]), qualifier=qualifier or "about")
    if m := re.fullmatch(r"(\d{3})0'?s", text):
        return Date(int(m[1]) * 10, qualifier="about", until=int(m[1]) * 10 + 9)
    if m := re.fullmatch(r"(\d{4})\s*(?:-|–|/|to|or)\s*(\d{4}|\d{2})", text):
        first, last = int(m[1]), int(m[2] if len(m[2]) == 4 else m[1][:2] + m[2])
        if last > first and (len(m[2]) == 4 or last > 12 + first // 100 * 100 or "/" in text):
            return Date(first, qualifier="about", until=last)
    if m := re.fullmatch(r"(\d{3,4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?", text):
        y, mo, d = int(m[1]), int(m[2] or 0), int(m[3] or 0)
    elif (m := re.fullmatch(r"(?:(\d{1,2})[\s-]+)?([A-Za-z]{3,9})\.?[\s,-]+(\d{3,4})", text)) and _month(m[2]):
        y, mo, d = int(m[3]), _month(m[2]), int(m[1] or 0)
    elif (m := re.fullmatch(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", text)) and _month(m[1]):
        y, mo, d = int(m[3]), _month(m[1]), int(m[2])
    else:
        return None
    return Date(y, mo, d, qualifier) if _valid(y, mo, d) else None
