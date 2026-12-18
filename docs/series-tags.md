# Footage by series (Dec 17, Part C of the build day)

Session 2 of the series work ([series.md](series.md) is Session 1): which moments of the bank could make which series, how dark
footage is told from a black screen, the owner's PS5 screenshots as marks, and the scout and a review page by series.

## 1. `bank.py tags`

```powershell
.\.venv\Scripts\python.exe bank.py tags                  # the stick's screenshots, and C:\AI\gta\screenshots if it is there
.\.venv\Scripts\python.exe bank.py tags --screens DIR    # screenshots from another folder
```

It **reads** `content_bank.json`, each recording's `index.json` and the sheets the index saved (`library\<stem>\frames`), and the
screenshots' names. It **writes one file**, `bank\series_tags.json`, whole or not at all. It indexes nothing, asks no model and
changes no record (`series_tags.py`; tagtest checks every other file's bytes before and after).

Each moment gets the series it could make, each with the reasons (code rules, no model; a hint where to look, not a verdict):

| series | why a moment is tagged |
|---|---|
| tests | on the bank's proof shelf; answers a shot-list question; a result on screen (crash, explosion, jump, fall, the stars going up or all going) with a payoff of 2/3 or more; or its lines say it tests |
| mystery | dark with detail (not black) and calm or a find; or its lines name a mystery's things (a cornfield, fog, an abandoned place, a figure, a glow ...) |
| cars | its lines name a car worth showing (sports car, supercar, auction, dealership ...), or a car walked round |
| npc | the bank's "reaction" kind; subtitles on screen (people talk); or its lines say someone reacts, yells, argues |
| meme | an impact (crash, fall, jump, explosion) with a payoff of 2/3 or more, on the action shelf or as its main event |

It also keeps each moment's light (`brightness`, `detail`: the sheets' mean and spread of gray, 0-255; `dark`, `black`).

## 2. Dark is not black

The safety question ("loading or black screen?") also says yes to night gameplay. Measured on Dec 17 on the recordings' own frames
(64x36, gray): black, a fade and the "wasted" screen are 15.1-15.9 of 255 with a spread of 0.2-4.0; the night side-encounter of
`_20261217165506` is 26.6-52.9 with a spread of 7.2-34.0. A loading screen that shows a picture is bright.

`safety.dark_not_black`: where the answer says "loading or black", the frames of those seconds are looked at (one a second, two at
least). When **every** frame is dark (under 60) and **none** is black (under 24 **and** flatter than 6), it is night gameplay: the
answer is taken off, and a `DARK, NOT BLACK` flag gives the numbers. Anything else blocks as before. The render's checks
(make_short) and the bank's labels (`bank.blocked`) use it; /launch doesn't.

(What the index and the bank called today's night footage, before and after: below, after the runs.)

## 3. The owner's PS5 screenshots

A PS5 screenshot's name says when it was taken; a recording's when it ended. `bank.py tags` places each screenshot in the recording
or saved clip whose seconds hold its time, and marks the moment there ("your screenshot at m:ss"). The scout shows it ("Your
marks"), and so does the set page. bank.html shows the tags and marks from the next `bank.py build` or `bank.py page` (`bank.py
tags` writes nothing else).

## 4. The scout and a set by series

```powershell
.\.venv-tts\Scripts\python.exe day_scan.py scout --day 2026-12-17 --series npc   # only the files with an npc moment
.\.venv-tts\Scripts\python.exe day_scan.py set npc                               # every npc moment of every day, one page
```

- Every scout.md now lists the file's series candidates and the owner's screenshots in it, in the file's own seconds (a cut's
  shifted from its recording's).
- `day_scan.py set <series>` writes `C:\AI\gta\review\sets\<series>\index.html` (a card a moment, the bank's pictures copied
  beside it, posted and rejected moments faded) and `set.md` (the same as text, for a reader such as Gemini).

## Checks

tagtest.py (9, new): every one failed before Part C (the module wasn't there, or the old rule blocked night gameplay).
