"""Build the two outputs from formatted rows:
- the Obsidian note: plain text in code blocks, for reading on a phone and easy hand editing
- the PDF: two columns and bold chords, printed by Microsoft Edge or Google Chrome in headless mode
"""

import html
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from songsheet.chords import STANDARD_TUNING, NOTE_NAMES, _parse_fingering, _parse_tuning

CSS = Path(__file__).resolve().parent / "print.css"

# US Letter with half-inch margins leaves 7.5 inches (540 points) across.
PAGE_WIDTH_PT = 540
CHAR_WIDTH_EM = 0.6021  # Menlo's character width as a share of the font size
FONT_SIZES = [12, 11.5, 11, 10.5, 10, 9.5, 9]  # tried largest first

BROWSERS = [
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]


def width_for(font_pt):
    """Characters that fit on one line of one column at this font size (one spare for safety)."""
    column = (PAGE_WIDTH_PT - 2 * font_pt) / 2  # the gap between columns is 2em
    return int(column // (CHAR_WIDTH_EM * font_pt)) - 1


def full_width_for(font_pt):
    return int(PAGE_WIDTH_PT // (CHAR_WIDTH_EM * font_pt)) - 1


# ---------- chord chart ----------

def _string_labels(tuning):
    if re.sub(r"\s", "", tuning) == STANDARD_TUNING:
        return ["e", "B", "G", "D", "A", "E"]
    return [NOTE_NAMES[n] for n in reversed(_parse_tuning(tuning))]


def chart_rows(order, fingerings, width, tuning=STANDARD_TUNING, alternatives=None):
    """The chord chart: names across the top, six strings below, high e on top.
    A chord with a second shape (alternatives) shows both, side by side under the same name.
    Starts a second chart underneath if the chords don't fit across."""
    labels = _string_labels(tuning)
    cells = []
    for name in order:
        for fingering in [fingerings.get(name)] + list((alternatives or {}).get(name, [])):
            frets = ["?"] * 6 if not fingering else ["x" if f is None else str(f) for f in _parse_fingering(fingering)]
            cells.append((name, frets, max([len(name), 2] + [len(f) for f in frets]) + 3))

    groups, group, used = [], [], 3
    for cell in cells:
        if group and used + cell[2] > width:
            groups.append(group)
            group, used = [], 3
        group.append(cell)
        used += cell[2]
    if group:
        groups.append(group)

    rows = []
    for g_index, group in enumerate(groups):
        if g_index:
            rows.append(("text", ""))
        names, col = [], 2
        for name, _, w in group:
            names.append((col + 2, name))
            col += w
        rows.append(("chords", names))
        for s in range(6):
            string = 5 - s  # high e first
            row = labels[s] + "|"
            for _, frets, w in group:
                row += "--" + frets[string] + "-" * (w - 2 - len(frets[string]))
            rows.append(("text", row + "-"))
    return rows


# ---------- rows to text and HTML ----------

def _chord_line(chords, wrap=lambda s: s):
    out, col = [], 0
    for c, name in chords:
        out.append(" " * (c - col) + wrap(name))
        col = c + len(name)
    return "".join(out)


def rows_to_text(rows):
    return "\n".join(_chord_line(v) if k == "chords" else v for k, v in rows)


def rows_to_html(rows):
    out = []
    for kind, value in rows:
        if kind == "chords":
            out.append(_chord_line(value, lambda n: f"<b>{html.escape(n)}</b>"))
        elif kind == "label":
            out.append(f"<b>{html.escape(value)}</b>")
        else:
            out.append(html.escape(value))
    return "\n".join(out)


# ---------- splitting tall sections ----------

# US Letter is 11 inches tall; half-inch margins leave 720 points. The title, the tuning line
# and the gaps around the chart take about 60 points. The line height is 1.2 times the font size.
PAGE_HEIGHT_PT = 720
HEADER_PT = 60
LINE_HEIGHT = 1.2
_TAB_ROW = re.compile(r"^\s*[A-Ga-g]\s*\|")


def column_rows(font_pt, chart, wide_rows=0):
    """Rows that fit in one column on page 1, under the title, the chord chart and any
    full-width tab (wide_rows, counting the gaps after each of its sections)."""
    used = HEADER_PT + (len(chart) + 1 + wide_rows) * font_pt * LINE_HEIGHT
    return int((PAGE_HEIGHT_PT - used) // (font_pt * LINE_HEIGHT)) - 1


def _is_tab(row):
    return row[0] == "text" and bool(_TAB_ROW.match(row[1]))


def _can_break_before(rows, i):
    before, here = rows[i - 1], rows[i]
    if before[0] == "chords":
        return False  # a chord row stays with the lyric under it
    if before[0] == "label":
        return False  # a section label stays with its first line
    if before == ("text", ""):
        return False  # a blank row (the gap between tab staves) stays with what follows
    if _is_tab(before) and _is_tab(here):
        # Inside a run of tab rows, only break between staves of six strings.
        run_start = i - 1
        while run_start > 0 and _is_tab(rows[run_start - 1]):
            run_start -= 1
        return (i - run_start) % 6 == 0
    if here[0] == "text" and here[1].startswith("  ") and not _TAB_ROW.match(here[1]):
        return False  # the wrapped end of a long line stays with its start
    return True


def split_tall(rows, max_rows):
    """Split a section taller than max_rows into pieces that each fit.
    Sections that fit stay whole; the PDF never splits them."""
    chunks = []
    start = 0
    while len(rows) - start > max_rows:
        cut = max((i for i in range(start + 1, start + max_rows + 1) if _can_break_before(rows, i)),
                  default=start + max_rows)
        chunks.append(rows[start:cut])
        start = cut
    chunks.append(rows[start:])
    return chunks


def split_everywhere(rows):
    """Split a section at every safe break, so the PDF can move to the next column
    anywhere it needs to. Used only when a song doesn't fit on one page otherwise."""
    cuts = [0] + [i for i in range(1, len(rows)) if _can_break_before(rows, i)] + [len(rows)]
    return [rows[a:b] for a, b in zip(cuts, cuts[1:]) if b > a]


# ---------- the two outputs ----------

def build_note(heading, details, chart, blocks, pdf_name):
    parts = [f"# {heading}", ""]
    if details:
        parts += [details, ""]
    parts += [f"Print version: [[{pdf_name}]]", "", "```", rows_to_text(chart), "```", "", "```",
              "\n\n".join(rows_to_text(b.rows) for b in blocks), "```", ""]
    return "\n".join(parts)


def build_html(heading, details, chart, blocks, font_pt, split_all=False):
    css = CSS.read_text().replace("--gss-font-size: 10.5pt", f"--gss-font-size: {font_pt}pt")
    details_html = f'<p class="details">{html.escape(details)}</p>' if details else ""
    # A section taller than a column would be pushed whole onto the next page, leaving
    # page 1 nearly empty. Those, and only those, are split into pieces that each fit.
    # split_all lets every section break across columns: the last resort for fitting one page.
    # Tab at the start of the song goes across the whole page, above the two columns.
    wide = [b for b in blocks if b.wide]
    wide_html = "".join(f"<pre>{rows_to_html(b.rows)}</pre>" for b in wide)
    max_rows = column_rows(font_pt, chart, sum(len(b.rows) + 1 for b in wide))
    body = ""
    for b in blocks:
        if b.wide:
            continue
        chunks = split_everywhere(b.rows) if split_all else split_tall(b.rows, max_rows)
        for n, chunk in enumerate(chunks):
            css_class = ' class="gss-continued"' if n < len(chunks) - 1 else ""
            text = rows_to_html(chunk)
            if text.startswith("\n"):
                text = "\n" + text  # HTML drops a newline right after <pre>; keep the blank row
            body += f"<pre{css_class}>{text}</pre>"
    body_class = "gss-body gss-tight" if split_all else "gss-body"
    return (
        f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}</style></head>'
        f'<body><div class="guitar-song-sheet"><h1>{html.escape(heading)}</h1>{details_html}'
        f"<pre>{rows_to_html(chart)}</pre>{wide_html}<div class=\"{body_class}\">{body}</div></div></body></html>"
    )


def find_browser():
    for path in BROWSERS:
        if Path(path).exists():
            return path
    for name in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    return None


def html_to_pdf(page_html, pdf_path):
    """Print the page to PDF with a headless browser. Returns the number of pages."""
    browser = find_browser()
    if not browser:
        raise RuntimeError("Needs Microsoft Edge or Google Chrome to make the PDF.")
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "sheet.html"
        page.write_text(page_html)
        subprocess.run(
            [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
             f"--user-data-dir={Path(tmp) / 'profile'}", f"--print-to-pdf={pdf_path}", page.as_uri()],
            check=True, capture_output=True, timeout=120,
        )
    return len(re.findall(rb"/Type\s*/Page[^s]", Path(pdf_path).read_bytes()))
