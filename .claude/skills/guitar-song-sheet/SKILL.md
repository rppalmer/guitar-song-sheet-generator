---
name: guitar-song-sheet
description: Turn a pasted guitar song (chords written above lyrics, from a website or typed) into a one-page printable song sheet with a chord chart, saved in the user's Obsidian vault as a note and a PDF. Use when the user pastes a song with chords, asks for a song sheet, or asks to add a song to their binder or Music folder.
---

# Guitar song sheet

Makes two files per song in the user's Obsidian vault, in a folder named "Artist - Title":

- **A note** (`.md`): plain text in code blocks. For reading on a phone and editing by hand.
- **A PDF**: one US Letter page, chord chart at the top, two columns, bold chords. For the binder.

The tool lives in this project's folder, the one that holds `songsheet/`. Run every command from there.

## About the user

- Plays acoustic rhythm guitar and sings. Recreational, not a pro. Can play barre chords.
- Their own arrangement is the authority, even when it differs from the recording.
- Their charts often write 0 for strings they don't play. They play D as xx0232 and B as x2444x.
- They want plain-English replies: short sentences, no jargon walls.

## Steps

1. **Get the artist and title.** If the paste doesn't make them clear, ask.

2. **Save the song text exactly as given** to a file in the scratchpad, such as `song.txt`. Copy it character for character. The spaces decide where each chord sits, so don't tidy them. Don't fix lyrics, typos or chords. If the user gave a file path, use that file instead.

   **Then delete the website text and the author's notes.** Don't ask first; the user wants this every time. Pastes from chord websites start with page text: the song title line, views and saves, author, difficulty, speed, "Transpose", and remarks like "not exactly like the original". Delete all of it, and any author remarks inside the song, such as "best I can do for this bit". Also delete end-of-song markers, like a lone "X" or "stop" on the last line. The user doesn't want the end of the song marked.

   Keep only what is needed to play the song:
   - The tuning and capo lines, as written. The tool reads them, even when the website runs them together, like "Tuning: Eb Ab Db Gb Bb EbCapo: No capo".
   - Chord shape lists, like "G: 3x0033". Delete the heading over them, like "Chord shapes:".
   - Section labels, lyrics, chords and tab.
   - A playing instruction that isn't already in the tuning, capo or chords. Examples are "let ring" or "palm mute the verse".

   If an author's note names a part that has no label, like "Intro arpeggios" above a tab, replace the note with the label, like **[Intro]**. Tell the user in one line what you removed.

   **Then add section labels if the song has none.** Don't ask first; do it every time. Without labels the tool sees the whole song as one section. It can't spot the repeated chorus, and it drops the blank lines between parts, so the sheet is one wall of text. Label it like this:
   - Split the song into parts at the blank lines. One blank line inside a part can just be a pause; two or more usually mean a new part. Use the lyrics to decide.
   - A part whose words come back later is the **[Chorus]**. If the chorus has two halves, keep them in one Chorus.
   - Parts with new words each time are **[Verse 1]**, **[Verse 2]** and so on.
   - A part that comes once, late in the song, with a different chord pattern is the **[Bridge]**.
   - Chord-only parts at the start or end are **[Intro]** or **[Outro]**. So are a few lines repeated at the very end, like a last line sung over and over.
   - If a repeat of the chorus differs only in a small way, like a backing-vocal echo in brackets left out, copy the first chorus over it, so it prints as just **[Chorus]**. Say so in your message, since it changes the words slightly.
   - Always condense the chorus. When later choruses are the chorus plus an extra line or two, print **[Chorus]** and put the extra lines under their own label, like **[Chorus ending]**. Do this without asking; the user always wants it. Mention it in one line.

   Put a blank line before each label. Tell the user the labels in one line, like "I labelled it Verse 1, Chorus, Verse 2, Chorus, Bridge, Verse 3, Chorus, Outro."

3. **Check it:**
   ```
   python3 -m songsheet check SONG.txt --artist "ARTIST" --title "TITLE"
   ```
   This prints a report and writes nothing.

4. **Tell the user only what needs their attention.** Read the report:
   - `problem: true` on a chord: say what their fingering really plays and what the tool used instead. Ask if that's right.
   - `source: "yours, fixed"`: mention it in one line, such as "I assumed you don't play the open low strings on C and D."
   - `source: "generated"`: say the shape was found by search and give it.
   - `source: "yours, variant"`: the song's shape has the right bass note but is one note off the chord, like G as 3x0033 (G5, no B). The tool keeps it and adds the usual shape beside it in the chord chart. Say this in one line per chord. Then the user can say whether they want both shapes, only theirs (`--no-alt G`), or only the usual one (`--fingering G=320003`).
   - `warnings`: pass each one on in plain words.
   - `sections`: check the order makes sense. A "(no label)" left after step 2 means a part you couldn't name: ask what it is.
   - `tabs`: say in one line what happened to each tab. "Replaced with chord names" means every note was part of a strummed chord, so the sheet shows the names instead. "Kept (picked notes)" means some strings are picked on their own, so the tab stays. A `repeat` above 1 means it prints once with a count, like "(x2)".

   If nothing needs attention, go straight to step 6.

5. **Apply the answers with options**, not by editing the song text:
   - `--fingering G=320003` (one per chord; repeat the option for more)
   - `--alt Amadd9=x02410` (a second shape for the chord chart; see "Second shapes" below)
   - `--capo 2`
   - `--tuning DADGAD`
   - `--no-alt G` (keep a variant shape without adding the usual one beside it)

   Apart from removing website and author text in step 2, only edit the saved song text to fix its structure, such as adding a missing section label, and only with the user's OK.

6. **Make it:**
   ```
   python3 -m songsheet make SONG.txt --artist "ARTIST" --title "TITLE" [options]
   ```
   If it refuses because the song already exists, ask before adding `--force`. The user may have edited that note by hand.

7. **Look at the PDF before saying it's done.** Read the PDF file and check that chords sit over words and nothing looks broken. Then tell the user where the files are, and whether the song fit on one page.

   If the PDF can't be read (for example, the reader says it needs poppler), turn page 1 into an image with the Mac's own previewer and read that instead:
   ```
   qlmanage -t -s 1700 -o SCRATCH_FOLDER "PATH/TO/SONG.pdf"
   ```
   This only shows page 1. The `pages` count in the report tells you if there are more. Never say the sheet is done without having looked at it one way or the other.

8. **If it fits on one page, leave it.** Some repetition is fine, like a last chorus printed in full. Don't offer to shorten a song that already fits.

   **If it doesn't fit on one page, look for more space to save and suggest it.** The tool already merges exact repeats. Look for what it can't decide on its own, and offer specific changes with the lines they'd save:
   - A section that matches an earlier one except for a few extra lines, like a Chorus 2 that is the Chorus plus an ending. Offer to print **[Chorus]** and then only the extra lines under their own label, like **[Chorus 2 ending]**.
   - Lines that are nearly identical, where only a word or a chord differs.
   - Long chord-only parts, like an outro, that could be written as a shorter pattern with a count.

   Make these changes in the saved song text only after the user agrees, then run `make` again with `--force`.

## Rules

- **Never change lyrics or chords on the sheet without saying so.** Suggestions go in your message, not on the sheet.
- **Don't invent a capo or a tuning.** Standard tuning is assumed unless the song or the user says otherwise.
- **Tuned-down songs keep their chord names.** In a song played half a step or a whole step down, write the chords as the shapes you finger, as if in standard tuning. This is how songs are usually written. Don't change the chord names to match the lower pitch. The tool does this on its own when every string is tuned down the same amount. It checks the shapes as standard chords and prints the tuning on the sheet, like "Tuning: half step down (Eb Ab Db Gb Bb Eb)". Drop D and DADGAD change the shapes, so for those the tool checks chords against the real tuning.
- **Drop "N.C." markers.** "N.C." means no chord: stop strumming there. The user doesn't want it on the sheet. Delete it from the song text, and delete a line that holds nothing else. (Decided 2026-12-12.)
- **Show a repeated chord once.** When a chord row over lyrics plays the same chord several times in a row, like "A A A D/F# D/F# G", write each one once: "A D/F# G". The user gets the timing and the number of strums from the song. Do this in the saved song text without asking, and mention it in one line. Leave chord-only lines alone, like an intro riff or a solo, where a repeat can mean another bar. (Decided 2026-12-12.)
- **Rename sounding-pitch chords to standard shapes, without asking.** Some pastes name the chords at the pitch you hear, not the shape you finger. This happens with chord-detection sites, and for bands that tune down, like Days of the New. The giveaway is lots of flat names, like Dbm, Gb, Db and Ab, with no tuning line. When you see this, move every chord up a half step to its standard-tuning shape: Dbm becomes Dm, Gb becomes G, Db becomes D, Ab becomes A. Keep each chord in the same column. Then add the line "Tuning: Eb Ab Db Gb Bb Eb" at the top, so the sheet says half step down. Tell the user in one line. The user decided this (2026-12-12); don't ask again.
- **Don't look the song up online** unless the user asks.
- **Don't do chord math from memory.** Use the checker:
  ```
  python3 -c "from songsheet.chords import check, identify; print(check('G', '320003')); print(identify('020030'))"
  ```
- **Lean toward the original chords and shapes.** Use the chord names and shapes the song gives. Don't swap in a different chord or a smaller shape unless there's a good reason, and then ask or say so. When the song gives no shape, the dictionary's full chord comes first, like the F# barre (244322). The easier version goes beside it in the chart, which the tool does on its own. Don't pass `--fingering` to make an easier shape the main one.
- **Simpler chords:** if a chord is hard (a barre, four fretted strings, or high on the neck), you may suggest an easier one in your message, like Cmaj7 to C. Say that it changes the sound. The user decides.
- **Second shapes:** when you suggest another way to play the same chord and the user likes it, don't replace their shape. Add yours with `--alt NAME=FRETS`. The chord chart then shows both shapes side by side under the same name. The song itself still just says the chord name, and the user picks which shape to play. Their shape stays first. The report checks each second shape under `alternatives`; pass on any that has `ok: false`.

## How the tool places chords

The tool does this; you don't need to.

- A chord in the middle of a word moves to the start of that word.
- A chord in the gap between words moves to the next word.
- Marked chords keep their mark on the sheet: `G*` (strum once) and `(E)` (a quick or optional chord). The chord chart lists them as plain G and E.
- A chord past the end of the words goes right after the last word. The user reads these as a change into the next line.
- Long lines wrap at word breaks, and each chord stays over its word. The note and the PDF wrap the same way.
- A repeated section with the same words and chords prints as just its label, like **[Chorus]**. Spacing and punctuation differences don't count, like an extra comma in one copy. If copies disagree, the first copy wins.
- Lines repeated back to back print once with a count. A chord-only line or a group of up to four chord-only lines goes on one line with bars between: `E D A C E | E (x2)`. A lyric line repeated on its own gets `(x3)` at the end. Groups of lyric lines are left as written, because a count after them is unclear.
- A repeated lyric line too long to fit on one row with its count prints in full each time, because a count after a wrapped line could be read as covering only its last part. If that keeps the song from fitting on one page at any size, the tool tries again with those lines printed once and the count on a row of its own, like `(both lines x3)`. It says so in `warnings`; pass it on. The report lists where this happened under `repeated_lines_merged_in`.
- The text size is the largest that fits on one page. The tool tries sizes in half-point steps, within the range set in `.env` (`SONGSHEET_LARGEST_FONT` and `SONGSHEET_SMALLEST_FONT`; 12pt down to 8pt if unset). The user prefers 8pt on one page to a second page (decided 2026-12-06), so this needs no asking. Going below the smallest setting (`--smallest 7.5`) still needs their OK. If even 8pt doesn't fit, print a verse's chord pattern once at its top when every line uses the same chords, then the lyrics below.
- In the PDF, a section stays in one column. Only a section taller than a whole column is split, between lines, so it doesn't push everything onto page 2.
- If a song still doesn't fit on one page at 8pt, the tool lets sections continue in the next column and shrinks the gaps between them. It never splits a chord row from its words, or a label from its first line. It says so in `warnings`; pass it on in one line. Only if that fails too is the song over a page. Then it uses the largest size that fits two pages. The user prints double-sided and flips the page, so the song reads page 1 left, page 1 right, then page 2. Two pages is fine once in a while for long or tab-heavy songs (the user's word, 2026-12-06); still try the condensing in step 8 first.

## How the tool handles tab

The tool does this too. Tab means rows like `e|---0---3---|`, one per string.

- Websites often wrap long tab, putting the end of each string on its own line below. The tool glues those ends back on.
- If every note in a tab is part of a chord, struck on three or more strings at once, the tab is swapped for the chord names. If the same name is already written just above the tab, it isn't repeated.
- If any string is picked on its own, the tab is kept. This includes a bass note followed by a chord.
- If a kept tab plays the same pattern two or more times, it prints once with a count, like "(x2)". Only the order of the notes counts, not the dashes between them.
- Long tab is broken into shorter staves that fit the column, at bar lines where possible.
- Tab at the start of the song, before any words are sung, prints across the whole page. It goes under the chord chart and above the two columns, so the tab runs in long unbroken staves. This is the user's rule (2026-12-12). Tab later in the song stays in its column, so the song still reads in order.
- Chord names written right above a tab stay over the bars they were written over. When the tab is cut into staves, each staff gets its own names.

## The chord book

`Chords.md` in the vault folder shows every chord shape used by any song sheet, as chord charts grouped by letter. It doesn't list which songs use them; the user didn't want that. `make` rebuilds it after every song, from the song notes themselves, so hand edits to a note show up. The report's `chord_book.new_shapes` lists shapes that weren't in it before; mention them in one line. To rebuild it by hand: `python3 -m songsheet chords`.

It also writes `Chords.pdf` beside it, for printing. Each chart is kept whole: a page break never splits one, and a letter or tuning heading stays with the chart under it. The PDF needs Microsoft Edge or Google Chrome, like the song sheets.

## Maintenance

- **Preferred shapes:** `data/chord-dictionary.json`. Run the tests after editing it; they check every entry.
- **Vault folder and text sizes:** `.env` in the project folder. `.env.example` lists the settings.
- **Tests:** `python3 -m unittest`. The PDF tests need Microsoft Edge or Google Chrome.
