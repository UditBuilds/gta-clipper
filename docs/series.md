# Series, game-audio shots, map shots and the opening report (Dec 16, 2026)

Four things `make_short.py` learned for the new kinds of footage. Each one is asked for in the script. A script that asks for
none of them is checked and rendered exactly as before, and `--check` prints exactly what it did.

```powershell
.\.venv-tts\Scripts\python.exe make_short.py examples\series\npc-irresponsible.json --check
```

## 1. Series: one name instead of nine settings

```json
{"title": "...", "series": "mystery", "lines": [...]}
```

`series.json` holds one entry per series. For each setting **the script wins, then the series, then the tool's default**.
`--check` (and a render) prints every setting and which of the three it came from; `log.json` keeps the same list.

| setting | what it does | allowed |
|---|---|---|
| `top_banner` | the title pill at the top from the first frame: `{"text", "until_s"}` | 1-5 words, 2-10 s; `null` for none |
| `music` | a file or a **folder** in `C:\AI\gta\music`, or `"auto"` | a folder: one of its tracks, the same one each time for a title |
| `music_volume` | 1 is normal, 0.5 is 6 dB quieter | above 0, up to 2 |
| `length_s` | how long the Short may be, `[shortest, longest]` | inside 18-60 s, so it can only be tighter |
| `payoff_flash_s` | how long the payoff shows at 0:00 ([payoff-first.md](payoff-first.md)) | 1.5-2.5 s |
| `closing_line` | the words to end on | spoken where a line's `"say"` has `{closing_line}` |
| `caption_style` | `word`, `phrase` or `v4` | |
| `game_music` | what the music does under a game-audio shot | `duck` or `cut` |
| `game_shot_volume` | how loud a game-audio shot's own sound is, 1 is normal | above 0, up to 1.5 (2 until Dec 17) |

An unknown series, a setting that isn't one or a wrong value stops `--check` and says which.

**The closing line** is never added by itself, because it needs a shot: write `"say": "{closing_line}"` in the last line (other
words may stand around it). `--check` says so when no line uses it.

**Numbers.** A banner or a closing line may hold `{n}`, filled in from the script's `"part": 3`: `"Comment a test for Part {n}."`.
The filled words go through the facts check like any others, so the number needs a confirmed fact on that line, as "Part 1"
and "Part 2" had. That is why the first values in `series.json` have no number in them.

### The first values

They are a starting point, not a finding. Tune them in `series.json`; no code changes.

| series | banner (until) | music (volume) | length | flash | captions | game music |
|---|---|---|---|---|---|---|
| `tests` | TESTED IN GTA 6 (8 s) | auto (1.5) | 18-45 s | 2.0 s | word | duck |
| `mystery` | GTA 6 MYSTERY (6 s) | the folder `music\mystery` (0.6) | 20-50 s | 1.5 s | v4 | cut, game sound 1.2 |
| `cars` | RARE CAR LOCATION (8 s) | auto (1.5) | 18-40 s | 2.0 s | word | duck, game sound 0.8 |
| `npc` | GTA 6 NPC REACTIONS (6 s) | auto (1.0) | 18-35 s | 1.5 s | word | cut |

## 2. Game-audio shots: the game speaks, the voice waits

```json
{"say": "Now turn your sound up.", "facts": [], "beats": [
  {"beat": "full", "file": "marked/Grand Theft Auto VI_20261211153839.webm", "at": "0:20.6"},
  {"beat": "card", "file": "marked/Grand Theft Auto VI_20261211153839.webm", "at": "0:21.9", "card_aspect": "16:9",
   "seconds": 2.3, "audio": "game", "game_music": "cut", "caption": "*Irresponsible!*"}
]}
```

- **`"audio": "game"`** on a `full` or `card` shot of a video, with its `"seconds"` (1-5). The voice stops for exactly that long.
  The shot stands before or after all the line's other shots; the line needs another shot for its words.
- **The sound** is brought to -16 LUFS (the voice is at -14), raised by 20 dB at most so near silence isn't turned into noise,
  times `game_shot_volume` (1.5 at most), then its peaks are held under -3 dBFS (Dec 17): a crash is a few ms quieter, the rest of
  the shot isn't touched, and it never reaches the mix's own limiter. No whoosh or hit of ours lands on the shot.
- **The voice is silent over exactly its frames** (Dec 17). The silence is cut into the voice on whole frames, inside the pause
  between the two lines, and the next line starts where the shot ends; so no breath before a first word and no end of a last word
  is under the game's sound. After the render's filters, voice.wav is set to 0 there, and a trace over -60 dB stops the render.
- **The music** (`game_music`, on the shot, the script or its series): `duck` takes it 8 dB below where it sits under the voice,
  `cut` stops it.
- **Captions** pause. `"caption"` shows your own words for the shot instead: one or two lines (`|`), `*cyan*`, checked against the
  facts like any words on screen.
- **Longer than 3 s** needs two shots, as the pacing check allows 3 s without a change: give the second `"follows": true` and
  another framing. Their sound is one piece, with no gap at the cut. A game-audio shot may only follow a shot whose length is
  fixed (another game-audio shot, or one with its `"seconds"` that gets them): after a shot whose length is only estimated, where
  its footage starts is known only after the render, so `--check` and the render refuse it (Dec 17).
- **Captions** of a game-audio shot are letters, numbers and punctuation: an emoji, or anything else the caption font can't draw,
  is refused (Dec 17; an emoji alone crashed).
- **As the payoff:** its sound plays under the hook line in the opening flash. When the script ends on it, the closing shot the tool
  adds runs on with the game's sound; that shot starts where the flash's seconds end, so the payoff must be at least
  `payoff_flash_s` long there, or the game's sound would jump (refused, Dec 17).

Not the same as `"sound": true`, which plays the footage quietly *under* the voice.

**What stops it** (`--check`, and again before and after a render):

- no sound there, or none for half a second of it (under -60 dB). The last seconds of a PS5 clip can be dead: `_20261211153839`
  goes silent at 26.6 s.
- the crop cuts the game's own subtitles. `subtitle_crop.py` looks for the text in the shot's frames. A full-screen shot shows
  32 % of the frame's width, a 4:5 card 45 %, a 1:1 card 56 %, a 16:9 card all of it; "Oh look at you! Irresponsible. / I bet you're
  not even going to offer to pay!" is 36 % wide. On 480 looks at real footage it missed no subtitle I could see, and three times took
  something else for one (water, a car's grille, grass). If it is wrong, a 16:9 card always passes. Since Dec 17 a crop is judged on
  its rows too (a lock-on that keeps the whole width but not the bottom of the frame cuts the subtitle as well), and frames that
  can't be read (ffmpeg fails, or fewer than 2 come back) stop the shot: they are never "no subtitles".

A faint sound and a shot over 3 s are warnings; a render keeps them as `FLAG: GAME AUDIO` lines in safety.txt (Dec 17). Swearing is
checked as before (Whisper on the finished Short, the subtitles in its first 7 s), but **Whisper misses a lot of game speech**, so:

**Listen to it** (Dec 17). Every game-audio shot, and a payoff flash that plays its sound, gets a `FLAG: LISTEN` line: in `--check`
(which runs no Whisper, and says so), and after a render in safety.txt and the printed lines, with how many words Whisper heard
inside those seconds of the finished Short and which. "No words" says it is not the same as clean; no speech-to-text says nothing
was checked. The flash's flag says the voice speaks over it, so a word count can't tell you what the game says there.

## 3. Map shots

```json
"approved": [{"file": "marked/....webm", "from_s": "0:02", "to_s": "0:08", "why": "I show where the car is", "map": true}]
```

Only you add an `"approved"` entry. With `"map": true`, the index's map label is let through inside those seconds (as a FLAG),
next to the cutscene and phone labels any approval lets through.

**A menu never is, even inside the approval.** The index has one label, `menu_map`, for maps, menus, shops and the weapon wheel, so
the label can't say which it is. The words can: the index's own line for those seconds must say "map", and none of menu, pause,
studio, settings, inventory, wardrobe, save, load or the weapon wheel. "Mini-map" and "mini map" are the HUD's corner, so they don't
count as the map (Dec 17). Of the 121 `menu_map` stretches in the index on Dec 16, 37 hold seconds that pass. When a shot is stopped,
the reason quotes the line. Every look of the index that covers those seconds counts (Dec 17): one with another label whose line
names a menu stops them too.

At a render the safety question ("menu or map?") is a FLAG there by the same test on its note. On nine looks at real maps it passed
eight; the ninth had the story list open over the map, which counts as a menu. Pick seconds with the plain map.

A loading screen, posted footage, the never-shown list and blood are stopped as before.

## 4. The opening report

`--check` prints it for a script that uses anything above, and with `--opening` for any script. It is information and warnings;
it never changes READY.

```
  Opening report, 0.0-1.5 s (it stops nothing):
    0.0-1.5 s: Grand Theft Auto VI_20261211153839.webm at 0:19.0-0:20.5; the index says: driving
    Movement: its busiest 0.2 s changes 4.23 of 255, at 0.1 s (a frozen picture is 0; the info Shorts of Dec 7 to 15 opened on 5.8-10.1)
    Words on screen at 0.0 s: the top banner 'GTA 6 NPC REACTIONS'
    First spoken word: 'What' at about 0.03-0.11 s (where it starts in every finished Short)
```

- **Movement** is meme mode's rule 2 measure (`meme_short.start_series`: how much a small gray copy changes from frame to frame).
  Only the number, not rule 2's verdict: that compares the first second with the rest of the finished cut, and `--check` has not made
  one. A `--review` render has the verdict (`opening.json`). It measures the recording's whole frame, not our crop, so its number
  can't be held against those in payoff-first.md, which are of finished Shorts. The scale it prints is measured the same way: 8.1,
  5.8, 10.1 and 10.1 for the info Shorts posted on Dec 7, 10, 11 and 15. It warns under 0.5.
- **Words** are our own (banner, open card, text card, label, a game-audio shot's caption), not the game's HUD.
- **The first word** is an estimate: 0.03-0.11 s in the 16 finished info Shorts.

## What `--check` reads now

It still starts no video encode, no Ollama, no Whisper and no voice, and takes no lock ([light-check.md](light-check.md)). For a
script that uses something above, it also reads the first 1.5 s of the opening footage and the few seconds of each game-audio shot.

## Proof scripts (not for posting)

`examples/series/npc-irresponsible.json` and `examples/series/tests-atm-winch.json`. The NPC one states no facts, so it can't prove
anything yet: a Short to post needs facts you confirmed. It starts at 19.0 s because the index calls the crash itself (14.0-18.5 s)
a cutscene, and only you can approve that.

Checks: `seriestest.py` (47: 28 of Dec 16, 19 of the review of Dec 17, [build-day-2026-12-17.md](build-day-2026-12-17.md)).
