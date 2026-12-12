"""Command-line tool. Prints a JSON report for the AI skill to read.

  python3 -m songsheet check SONG.txt --artist "Test Band" --title "Paper Lantern"
      Reads the song and reports chord problems. Writes nothing.

  python3 -m songsheet make SONG.txt --artist "Test Band" --title "Paper Lantern"
      Writes "<Artist> - <Title>/<Artist> - <Title>.md" and ".pdf" into the output folder
      (data/config.json, or --out). Refuses to replace an existing song without --force.

Options for both:
  --capo N                  capo fret, if the song text doesn't say
  --tuning DADGAD           tuning, if the song text doesn't say. "half step down" works too;
                            a guitar tuned down as a whole keeps the usual chord names.
  --fingering G=320003      use this fingering (repeatable); overrides the song's chart
  --alt Amadd9=x02410       also show this shape in the chord chart, next to the main one
                            (repeatable). The song still just says "Amadd9"; the player picks.
  --smallest 7.5            how small the text may get to fit one page. Default 8: the user
                            prefers 8pt on one page to a second page.
  --no-alt G                when the song's own shape is a close variant (G5 for G), the tool
                            keeps it and adds the usual shape beside it. A full barre chord from
                            the dictionary gets its easier version beside it. This leaves those out.

  python3 -m songsheet chords
      Rebuilds the chord book (Chords.md in the output folder): every chord shape used by
      any song sheet, with the songs that use it. `make` does this after every song.
"""

import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

from songsheet import chordbook
from songsheet.chords import STANDARD_TUNING, _parse_tuning, check, describe_tuning, parse_chord, steps_down
from songsheet.format import chord_order, collapse_repeats, fit, layout
from songsheet.parse import parse_song, read_tuning
from songsheet.tab import resolve_tabs
from songsheet.render import (
    FONT_SIZES, build_html, build_note, chart_rows, full_width_for, html_to_pdf, width_for,
)
from songsheet.voicings import choose_fingering, dictionary_alts, load_dictionary

CONFIG = Path(__file__).resolve().parent.parent / "data" / "config.json"


def _safe_filename(text):
    return re.sub(r'[\\/:*?"<>|]', "", text).strip()


def _suspicious_lines(song):
    """Lyric lines that are mostly chord names: probably a chord line with a chord we couldn't read."""
    out = []
    for s in song.sections:
        for line in s.lines:
            if line.kind != "lyric":
                continue
            words = line.lyric.split()
            chordish = 0
            for w in words:
                try:
                    parse_chord(w)
                    chordish += 1
                except ValueError:
                    pass
            if len(words) >= 2 and chordish * 2 >= len(words):
                out.append(line.lyric.strip())
    return out


def _prepare(args):
    text = sys.stdin.read() if args.song == "-" else Path(args.song).read_text()
    song = parse_song(text)
    warnings = []

    if args.capo is not None:
        song.capo = args.capo
    if args.tuning:
        song.tuning = read_tuning(args.tuning)
    # The tuning chords are checked against. A guitar tuned down as a whole (half step down)
    # keeps the usual shape names, so its chords are checked as if in standard tuning.
    tuning = STANDARD_TUNING
    if song.tuning:
        try:
            if not steps_down(song.tuning):
                tuning = song.tuning
        except ValueError:
            warnings.append(f"Couldn't read the tuning {song.tuning!r}; checked chords against standard tuning.")

    tabs = resolve_tabs(song, tuning)

    overrides = {}
    for item in args.fingering or []:
        name, _, frets = item.partition("=")
        overrides[parse_chord(name).name] = frets.strip()
    supplied = {**song.fingerings, **overrides}

    alternatives = {}
    for item in args.alt or []:
        name, _, frets = item.partition("=")
        alternatives.setdefault(parse_chord(name).name, []).append(frets.strip())

    dictionary = load_dictionary()
    order = chord_order(song.sections)
    choices = [choose_fingering(name, supplied.get(name), dictionary, tuning, exact=name in overrides)
               for name in order]
    no_alt = {parse_chord(name).name for name in args.no_alt or []}
    easier = dictionary_alts()
    for choice in choices:
        # A full chord from the dictionary gets its easier version beside it, unless --no-alt.
        if choice["source"] == "dictionary" and choice["chord"] not in no_alt:
            for f in easier.get(choice["chord"], []):
                if f not in alternatives.get(choice["chord"], []):
                    alternatives.setdefault(choice["chord"], []).append(f)
        # The usual shape goes next to a kept variant, unless --no-alt says otherwise.
        usual = choice.get("suggested_alt")
        if usual and choice["chord"] not in no_alt and usual not in alternatives.get(choice["chord"], []):
            alternatives.setdefault(choice["chord"], []).insert(0, usual)
    for choice in choices:
        alts = alternatives.get(choice["chord"])
        if alts:
            choice["alternatives"] = [
                {"fingering": f, "ok": (r := check(choice["chord"], f, tuning))["ok"],
                 "notes": r["notes"], "missing": r["missing"], "extra": r["extra"]}
                for f in alts
            ]
    unused_alts = [n for n in alternatives if n not in order]
    if unused_alts:
        warnings.append(f"--alt was given for chords the song never uses: {', '.join(unused_alts)}.")
    unused = [n for n in song.fingerings if n not in order]
    if unused:
        warnings.append(f"The chord chart lists chords the song never uses: {', '.join(unused)}.")
    for line in _suspicious_lines(song):
        warnings.append(f"This line looks like chords but has something I couldn't read: {line!r}")

    sections = [f"{s.label or '(no label)'}{' (repeat)' if ref else ''}" for s, ref in collapse_repeats(song.sections)]
    details = []
    if song.capo:
        details.append(f"Capo {song.capo}")
    if song.tuning:
        details.append(f"Tuning: {describe_tuning(song.tuning)}")

    merged = [b.label or "(no label)" for b in layout(song, width_for(FONT_SIZES[0]), wide_width=full_width_for(FONT_SIZES[0])) if b.merged_repeats]
    report = {
        "song": f"{args.artist} – {args.title}",
        "capo": song.capo,
        "tuning": describe_tuning(song.tuning) if song.tuning else "standard",
        "sections": sections,
        "repeated_lines_merged_in": merged,
        "chords": choices,
        "tabs": tabs,
        "warnings": warnings,
    }
    fingerings = {c["chord"]: c["fingering"] for c in choices}
    return song, order, fingerings, alternatives, " · ".join(details), tuning, report


def cmd_make(args):
    song, order, fingerings, alternatives, details, tuning, report = _prepare(args)
    out_root = Path(args.out or json.loads(CONFIG.read_text())["output_folder"]).expanduser()
    name = _safe_filename(f"{args.artist} - {args.title}")
    folder = out_root / name
    note_path, pdf_path = folder / f"{name}.md", folder / f"{name}.pdf"
    if note_path.exists() and not args.force:
        print(json.dumps({"error": f"{note_path} already exists. Use --force to replace it."}))
        return 2

    heading = f"{args.artist} – {args.title}"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_pdf = Path(tmp) / "sheet.pdf"

        def pages_for(blocks, font_pt, split_all=False):
            chart = chart_rows(order, fingerings, full_width_for(font_pt), tuning, alternatives)
            return html_to_pdf(build_html(heading, details, chart, blocks, font_pt, split_all), tmp_pdf)

        sizes = FONT_SIZES + [f for f in (8.5, 8, 7.5, 7) if args.smallest and f >= args.smallest]
        result = fit(song, sizes, width_for, pages_for, wide_width_for=full_width_for)
        if result.pages > 1:
            # Last resort: let sections break across columns, which fills the gaps
            # that whole sections leave at the bottom of a column.
            split = fit(song, sizes, width_for, lambda b, f: pages_for(b, f, split_all=True), wide_width_for=full_width_for)
            if split.pages == 1:
                result = split
                report["warnings"].append(
                    "It only fits on one page with some sections continuing in the next column.")
            else:
                # Two pages, then: the largest size that fits two pages, with sections
                # whole or continuing in the next column, whichever allows larger text.
                whole = fit(song, sizes, width_for, pages_for, max_pages=2, wide_width_for=full_width_for)
                cont = fit(song, sizes, width_for, lambda b, f: pages_for(b, f, split_all=True), max_pages=2, wide_width_for=full_width_for)
                options = [(r, flag) for r, flag in ((whole, False), (cont, True)) if r.pages <= 2]
                if options:
                    result, flag = max(options, key=lambda o: (o[0].font_pt, not o[1]))
                else:
                    flag = False
                pages_for(result.blocks, result.font_pt, split_all=flag)  # the PDF of the one chosen
        # fit() returns the layout it rendered last, so tmp_pdf already holds its PDF.
        font_pt, width, blocks, pages = result.font_pt, result.width, result.blocks, result.pages
        chart = chart_rows(order, fingerings, full_width_for(font_pt), tuning, alternatives)
        report["repeated_lines_merged_in"] = [b.label or "(no label)" for b in blocks if b.merged_repeats]
        if result.merged_long_repeats:
            report["warnings"].append(
                "Long repeated lines printed in full didn't fit on one page, so they print once "
                "with a count on its own line, like \"(both lines x3)\".")
        if pages > 1:
            report["warnings"].append(f"Doesn't fit on one page even at {sizes[-1]}pt, so it's {pages} pages "
                                      f"at {font_pt}pt. Reading order: page 1 left, page 1 right, then page 2.")
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tmp_pdf, pdf_path)
    note_path.write_text(build_note(heading, details, chart, blocks, pdf_path.name))

    book, added = chordbook.update(out_root)
    report.update({"font_size": font_pt, "line_width": width, "pages": pages,
                   "files": {"note": str(note_path), "pdf": str(pdf_path)},
                   "chord_book": {"file": str(book), "new_shapes": [f"{n} {f}" for n, f in added]}})
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def cmd_check(args):
    *_, report = _prepare(args)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def cmd_chords(args):
    out_root = Path(args.out or json.loads(CONFIG.read_text())["output_folder"]).expanduser()
    book, added = chordbook.update(out_root)
    print(json.dumps({"chord_book": {"file": str(book), "new_shapes": [f"{n} {f}" for n, f in added]}},
                     indent=2, ensure_ascii=False))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="songsheet", description="Make one-page guitar song sheets.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("chords", help="rebuild the chord book in the output folder")
    p.add_argument("--out", help="folder to read and write (default: the vault folder in data/config.json)")
    p.set_defaults(func=cmd_chords)
    for name, func in (("check", cmd_check), ("make", cmd_make)):
        p = sub.add_parser(name)
        p.add_argument("song", help="song text file, or - to read from stdin")
        p.add_argument("--artist", required=True)
        p.add_argument("--title", required=True)
        p.add_argument("--out", help="folder to write into (default: the vault folder in data/config.json)")
        p.add_argument("--capo", type=int)
        p.add_argument("--tuning")
        p.add_argument("--fingering", action="append", help="NAME=FRETS, e.g. G=320003")
        p.add_argument("--alt", action="append",
                       help="NAME=FRETS: a second shape to show in the chord chart, e.g. Amadd9=x02410")
        p.add_argument("--no-alt", action="append",
                       help="NAME: don't add the usual shape next to a kept variant, e.g. G")
        p.add_argument("--force", action="store_true", help="replace an existing song")
        p.add_argument("--smallest", type=float, default=8,
                       help="smallest text size allowed to fit one page (default 8; 7 at the least)")
        p.set_defaults(func=func)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
