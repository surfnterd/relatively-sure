"""The relatively command."""
import argparse
import functools
import http.server
import json
import shutil
import sys
import tempfile
from importlib import resources
from pathlib import Path

from . import __version__, gedcom, notes, privacy, site

MARK = ".relatively-sure-site"


def _made(out):
    """(kind of site, files an earlier build made), from the marker file."""
    try:
        note = json.loads((Path(out) / MARK).read_text(encoding="utf-8"))
        root = Path(out).resolve()
        return note["kind"], {f for f in note["files"] if root in (root / f).resolve().parents}
    except (OSError, ValueError, KeyError, TypeError):
        return "", set()


def _swap(fresh, out):
    """Put the finished site in place in one go, and never replace a folder we did not make."""
    out = Path(out)
    others = [p for p in out.iterdir() if not p.name.startswith(".") and p.name != "CNAME"] if out.exists() else []
    if others and not (out / MARK).exists():
        raise SystemExit(f"{out} has other files in it. Choose an empty or new folder for the site.")
    out.mkdir(parents=True, exist_ok=True)
    keep = {p.relative_to(fresh) for p in fresh.rglob("*") if p.is_file()}
    before = _made(out)[1]
    clash = [r for r in keep if (out / r).exists() and r.as_posix() not in before and r.name != MARK]
    if clash:
        raise SystemExit(f"{out / clash[0]} is there already and Relatively Sure did not make it. Move it, or choose another folder.")
    for rel in sorted(keep, key=lambda r: r.suffix == ".html"):   # pictures first, then the pages that use them
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fresh / rel, out / rel)
    # only take away what an earlier build put there: the folder may also hold .git, CNAME and the like
    for old in before - {r.as_posix() for r in keep}:
        if (out / old).is_file():
            (out / old).unlink()
        folder = (out / old).parent
        while folder != out and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent


def _stop_if_named(fam, texts, what):
    """Look through finished text for hidden people, and stop if one is named."""
    found, look, pages = privacy.search(fam, texts)
    if found or not pages:
        for pid, name, living, where in found:
            print(f"stopped: {where} names {name} ({pid}.md), who is {'living' if living else 'private'}", file=sys.stderr)
        raise SystemExit(f"{what} Take the names out of those notes, or link them as [[note-name]]. "
                         "If it is somebody else with the same name, add it to allow-names in family.toml.")
    print(f"checked {pages} file{'s' * (pages != 1)} for the names of living and private people: none found")
    for word, why, where in look:
        print(f"look: '{word}' {why}. It is on {', '.join(where[:3])}" + (f" and {len(where) - 3} more" if len(where) > 3 else ""), file=sys.stderr)


def build(folder, out, public):
    kind = "public" if public else "family"
    out = Path(out or ("site-public" if public else "site"))
    if _made(out)[0] not in ("", kind):
        raise SystemExit(f"{out} holds the {_made(out)[0]} site. Choose another folder, so the two are never mixed up.")
    fam = notes.load(folder)
    if not fam.people:
        raise SystemExit(f"No notes found in {folder}. Try: relatively demo my-family")
    for problem in fam.problems:
        print("check:", problem, file=sys.stderr)
    shown = privacy.public_copy(fam) if public else fam
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / "site"
        fresh.mkdir()
        maker = site.Site(shown, fresh, public)
        count = maker.build()
        files = sorted(p.relative_to(fresh).as_posix() for p in fresh.rglob("*") if p.is_file())
        (fresh / MARK).write_text(json.dumps({"made by": "relatively-sure", "kind": kind, "files": files}))
        if public:
            _stop_if_named(fam, fresh, "Nothing was published.")
        _swap(fresh, out)
    who = "for anyone to see" if public else "for family only, living people included"
    print(f"{count} people, {who}: {Path(out) / 'index.html'}")


def serve(folder, port):
    with tempfile.TemporaryDirectory() as tmp:
        out, seen = Path(tmp) / "site", [None]

        def stamp():
            return sorted((str(p), p.stat().st_mtime_ns) for p in Path(folder).rglob("*") if p.is_file())

        def refresh():
            now = stamp()
            if now != seen[0]:
                seen[0] = now
                try:
                    build(folder, out, False)
                except (SystemExit, Exception) as e:
                    print("not rebuilt:", e, file=sys.stderr)

        class Handler(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                if self.path.split("?")[0].endswith(("/", ".html")):
                    refresh()
                super().do_GET()

            def end_headers(self):
                self.send_header("Cache-Control", "no-store")
                super().end_headers()

            def log_message(self, *a):
                pass

        refresh()
        try:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=str(out)))
        except OSError:
            raise SystemExit(f"Something else is using port {port}. Try: relatively serve {folder} --port {port + 1}")
        with server as httpd:
            print(f"Open http://127.0.0.1:{port} and edit your notes. Ctrl+C stops it.")
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")   # a name this terminal has no letters for must not stop the work
    top = argparse.ArgumentParser(prog="relatively", description="Make a family history website from a folder of notes.")
    top.add_argument("--version", action="version", version=__version__)
    sub = top.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("demo", help="make a folder holding an invented family, to look at or start from")
    c.add_argument("folder")
    c = sub.add_parser("build", help="make the website")
    c.add_argument("folder")
    c.add_argument("--out", help="where the website goes (default: site, or site-public with --public)")
    c.add_argument("--public", action="store_true", help="hide everyone living or private, then check no page names them")
    c = sub.add_parser("serve", help="look at the website on this computer while you write")
    c.add_argument("folder")
    c.add_argument("--port", type=int, default=8080)
    c = sub.add_parser("check", help="look for mistakes in the notes")
    c.add_argument("folder")
    c = sub.add_parser("import", help="turn a GEDCOM file into notes")
    c.add_argument("file")
    c.add_argument("folder")
    c = sub.add_parser("export", help="write the family as a GEDCOM file")
    c.add_argument("folder")
    c.add_argument("file")
    c.add_argument("--everyone", action="store_true", help="include living and private people")
    a = top.parse_args(argv)

    if a.cmd == "demo":
        if Path(a.folder).exists():
            raise SystemExit(f"{a.folder} is already there. Choose a new folder name.")
        with resources.as_file(resources.files("relatively_sure") / "demo") as src:
            shutil.copytree(src, a.folder)
        print(f"Made {a.folder}. Next: relatively serve {a.folder}")
    elif a.cmd == "build":
        build(a.folder, a.out, a.public)
    elif a.cmd == "serve":
        serve(a.folder, a.port)
    elif a.cmd == "check":
        fam = notes.load(a.folder)
        print("\n".join(fam.problems) or "Nothing wrong found.")
        print(f"{len(fam.people)} people read, {sum(p.living for p in fam.people.values())} taken to be living.")
        raise SystemExit(1 if fam.problems or not fam.people else 0)
    elif a.cmd == "import":
        count, lost = gedcom.import_file(a.file, a.folder)
        print(f"{count} people written to {Path(a.folder) / 'people'}")
        if lost:
            print("Not carried over: " + ", ".join(f"{t} ({n})" for t, n in sorted(lost.items())))
    elif a.cmd == "export":
        fam = notes.load(a.folder)
        if Path(a.file).exists():
            raise SystemExit(f"{a.file} is already there. Choose a new name.")
        text = gedcom.export(fam if a.everyone else privacy.public_copy(fam))
        if not a.everyone:
            _stop_if_named(fam, text, "Nothing was written.")
        Path(a.file).write_text(text, encoding="utf-8")
        print(f"Written to {a.file}" + ("" if a.everyone else ", living and private people hidden"))


if __name__ == "__main__":
    main()
