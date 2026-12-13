# Guitar song sheets

Turns a song written as chords over lyrics into a one-page sheet for a binder, plus a plain-text note for reading on a phone in Obsidian.

The usual way in is the `guitar-song-sheet` skill in `.claude/skills/`. Paste a song into Claude Code in this folder and ask for a song sheet. The skill explains each step.

## Running it by hand

```
python3 -m songsheet check SONG.txt --artist "Test Band" --title "Paper Lantern"
python3 -m songsheet make  SONG.txt --artist "Test Band" --title "Paper Lantern"
```

`check` reports chord problems and writes nothing. `make` writes `Artist - Title/Artist - Title.md` and `.pdf` into the output folder set in `.env`.

## Settings

Copy `.env.example` to `.env` and edit it. `.env` stays out of git. A setting already set in the shell wins over the file.

- `SONGSHEET_OUTPUT_FOLDER`: where each song's folder goes, along with the chord book. Default: `output/` in this project.
- `SONGSHEET_LARGEST_FONT` and `SONGSHEET_SMALLEST_FONT`: the range of text sizes, in points. Default 12 to 8. The tool uses the largest size in the range, in half-point steps, at which the song fits on one page. The smallest can't go below 7.

`make` also rebuilds `Chords.md` in the vault folder: every chord shape used by any song sheet, as chord charts grouped by letter. `python3 -m songsheet chords` rebuilds it on its own. It also writes `Chords.pdf`, a printable copy where page breaks never split a chord chart.

Options: `--capo N`, `--tuning DADGAD` ("half step down" works too; a guitar tuned down as a whole keeps the usual chord names), `--fingering G=320003` (repeatable), `--alt G=320033` (a second shape shown next to the first in the chord chart; repeatable), `--no-alt G` (don't add the usual shape next to a kept variant like G5 for G), `--smallest 7.5` (how small the text may get to fit one page; overrides `SONGSHEET_SMALLEST_FONT` for one song), `--out FOLDER`, `--force`.

## What's where

- `songsheet/parse.py`: reads the pasted song. Handles section labels, chord charts, capo and tuning.
- `songsheet/chords.py`: works out the notes a fingering plays and checks them against the chord name.
- `songsheet/voicings.py`: picks the fingering for each chord. Order: yours, yours with unplayed strings muted, the dictionary, then a search for a simple shape.
- `songsheet/tab.py`: guitar tab inside a song. Swaps strummed-chord tab for chord names, keeps picked tab, prints repeats once with a count, and breaks long tab to fit a column.
- `songsheet/format.py`: places chords over words, wraps lines, collapses repeated sections.
- `songsheet/render.py` and `print.css`: build the note and the PDF. The PDF is printed by Microsoft Edge or Google Chrome in headless mode.
- `songsheet/chordbook.py`: builds the chord book from the chord charts in the song notes.
- `data/chord-dictionary.json`: preferred shapes. Edit freely; the tests check every entry.

Needs Python 3.10 or newer and Microsoft Edge or Google Chrome. Nothing else to install.

## Tests

```
python3 -m unittest
```
