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
- **Those captioned words count** towards the 55-200 spoken words, with the voice's own (Dec 22, the owner), so the game's dialogue can
  tell most of a Short. A speaker's name in capitals (`COP:`) doesn't count. The length is still estimated from the voice's words plus the
  shots' `"seconds"`.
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

**When what looks like blood isn't (Dec 24).** The local model took a man's red tattoo sleeve for blood. He lay on the grass, and "a body and
blood" is never shown. Once you have watched those seconds yourself, say so:

```json
"approved": [{"file": "marked/....webm", "from_s": "2:46", "to_s": "2:50", "why": "It's his red tattoo, not blood", "blood": true}]
```

- It lets only "a body and blood" through, as a FLAG with your reason, and only where every look that saw blood lies wholly inside
  those seconds. A second outside them stops the Short as before, so keep the shots inside.
- Everything else still stops it there: cutscene, phone, menu and loading labels and answers (they need an entry of their own), a child
  near harm, blood in the first 7 seconds, posted footage, the bank's never-shown list, swearing.
- `--check` can't tell you about blood: only a render asks the safety question.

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

## 5. One story (Dec 18, Part 2 A)

The owner rejected Part 4 (#73): its line 1 started the security car's story, then it jumped to unrelated things. Each event is
now its own Short, told in order after the opening payoff. The `story` series is Part 1's look (no top banner, v4 captions, music
`auto` at the normal volume, 18-45 s) with `line_payoff_full` and a new setting, `one_story`, on; any script may set
`"one_story": true` itself.

With `one_story`, `--check` prints one line, and a WARNING for what breaks the rule (never a NOT READY):

```
  One story: 1 event (Grand Theft Auto VI_20261216152321 1:08.6-2:04.5 (lines 1, 2, 3, 4, 5)), in order after the opening
  WARNING: one story: the shots come from 2 events: ...; tell one in a Short
  WARNING: one story: line 2 goes back in the recording: ... 0:22.6 comes after 0:56.0 (line 1); after the opening payoff the story runs forward
```

- **An event** is one recording (a saved clip counts as the recording it was cut from, by its name's time), its shots no more
  than `STORY_GAP_S` (90 s) apart. The longest gap inside one story on Dec 18 was 66 s: the drive from the red light to the
  burning field in the mystery Short.
- **In order:** after the opening payoff, each shot starts no earlier in its recording than the shot before it (0.25 s of
  slack). The payoff flash at 0:00 is left out (it shows the end first by design), and the payoff in its own place is in order.

## 6. The opening report: a card, and the light (Dec 18, Part 2 B)

Two more lines in the opening report (`--check` with a series, or `--opening`):

- `WARNING: the first shot is a card (16:9), not full screen`: line 1's first shot, or the payoff flash shown as its card. #74
  opened on the red dot in a 16:9 card.
- `Light: 46.9 of 255, ...` and, under `OPENING_DARK`, `WARNING: the opening is darker than any Short you posted`.

**The light** is the recording's own gray level (0-255) under each shot's crop, 4 frames a second over 0-1.5 s, averaged by how
long each shot is up: what can be measured before a render. **The limit is 51.0**, the darkest opening of the owner's posted
Shorts measured the same way (`make_short.posted_opening_lights`; seriestest checks the number against the real folder):

| posted Short | light |
|---|---|
| 10b, Rob a GTA 6 pawn shop with zero stars (drafts-2026-11-28) | 51.0 |
| 4 Things I Tested Part 2 (Dec 10) | 66.0 |
| You can actually work out in GTA 6 (Nov 29) | 66.5 |
| Your phone fixes wrecked cars (Dec 1) | 67.2 |
| What happens if you stand in the road (Dec 11) | 83.6 |
| Get this garage for free (Dec 15) | 92.3 |
| How GTA 6 cops know you did a crime (/launch, Nov 19) | 102.3 |
| How to make GTA 6 cops forget you (Nov 19) | 107.7 |
| My last ride in GTA 5 (Nov 18) | 108.3 |
| 5 Things I Tested Part 1 (Dec 7) | 120.0 |

The other 12 posted Shorts (the memes, the hand-made ones, most of /launch's) have no log.json that names their opening footage,
so they can't be measured this way. Measured on the finished files instead (which have the grade, the vignette and our captions,
so they are darker and can't be held against a --check number), the two night memes opened at 12.7 and 19.8.

**Why #75's dark opening passed.** Nothing measured an opening's light. safety.py's dark rule (`dark_not_black`, Dec 17) is not a
brightness limit: it only decides, when the safety question answers "loading or black screen", whether that is a real black screen
(it blocks) or night gameplay (a flag). #75's opening (`_20261217175655` at 0:33.2, the container's doors opening) was never called
"loading or black", so the rule never ran, and the opening report measured movement only. Measured now it is **46.9**, darker than
every posted Short, and warns; #74's red dot in a card is 40.9 and warns twice (card, light). Today's openings: the security car
130.0, the showroom 162.2, the burning wreck 60.8, the sobriety test 68.3.

## 7. Hiding the game's subtitles (Dec 18, Part 2 C)

```json
{"beat": "full", "file": "marked/....webm", "at": "2:16.4", "hide_subtitles": true}
```

On a video shot (`full`, `card` or `lockon`), `"hide_subtitles": true` blurs the part of the frame GTA 6 writes its subtitles in
(`explainer.HIDE_BAND`: 15-85 % across, 72-99 % down, a 16 px blur) before the shot is cropped, so a line that swears can't be
read. Off by default: a shot without it goes through exactly the filters it had before (seriestest compares `source_graph` with
a copy of the Dec 17 one).

**Better than the blur: a tighter shot (Dec 22).** `"tighter": 1.4` on a `full` video shot frames it that many times closer (over 1, up
to 2) around its `focus`, so give the focus as `[x, y]`. The game's subtitles start at 79 % of the height; a shot that ends above
that leaves them out of the picture. Add `"hide_subtitles": true` as well: on a tighter shot it blurs nothing, it only says that the
subtitles are not on screen, and a shot that still reaches them is refused. For `"tighter": z`, a focus of `y = 0.785 - 0.5 / z` ends
the picture just above them. Not carried yet: the payoff flash of `"open_on": "payoff"` and the closing shot added with it
(make_short.py) copy `hide_subtitles` alone, so those two would still be blurred.

```json
{"beat": "full", "file": "input/....webm", "at": "0:28.5", "focus": [0.34, 0.41], "tighter": 1.35, "hide_subtitles": true}
```

- The safety's subtitle reading skips that shot's seconds (the first 7 s rule and the later PROFANITY flags), because they are not
  on screen; blood there is still looked for.
- A game-audio shot that hides its subtitles is not stopped for a crop that cuts them.
- It hides the game's words only: what is heard is checked as before (Whisper), and a game-audio shot still says FLAG: LISTEN.
- The band covers the right edge of the big minimap (it ends at 23.4 % across) only where that is in the picture: a 16:9 card.

**The framing rule (Dec 25, the owner):** start with the widest framing that shows the player and what is happening around him.
`"tighter": 1.28` with a focus y of about 0.39 is the widest that still hides the game's subtitles. Go closer only for a detail the
viewer must read or see. Nobody is cut in half, and no game button is half cut at the edge. No framing stays up longer than about 2 s,
except the opening (one unbroken shot until the question ends, section 8).

**A piece of the game's own screen over the shot (Dec 24).** GTA 6 writes "+ $1,053" at the right edge of its picture, and no 9:16 part of
the picture holds that and the people in the middle. `"inset"` on a `full` video shot lays that piece of the same frames over it:

```json
{"beat": "full", "file": "marked/....webm", "at": "2:47.7", "focus": [0.46, 0.55], "tighter": 1.3,
 "inset": {"box": [1742, 408, 150, 40], "zoom": 4, "at": [510, 560]}}
```

`box` is x, y, width and height in the footage's own pixels, `zoom` how many times larger it is shown (up to 5), `at` where its middle goes on
the 1080x1920 screen. It gets a thin white edge. It must stay in the safe area above the captions, and it can't go with a label, marks, an open
card, a top banner or a subscribe pill, or show the rows of subtitles that the shot hides.

## 8. The opening: line 1's own shot unless asked (Dec 19)

**The owner's rules for every new Short since Dec 25** (they replace the fast recipe of Dec 24-25: speed 1.15, first cut at 1.0-1.5 s).
The numbers behind them, and what they don't prove, are in docs/opening-data.md:

- `"speed": 1.0`.
- Line 1 is a question with "GTA 6" in it. The narrator starts at 0:00, and nobody else speaks before the question is over.
- Line 1 plays over **one unbroken shot**, about 3 s or longer, until the question ends.
- That shot shows what the question names, large and clear, and something moves in its first second. It never shows the answer.
- The rest stays: wide framing, no nearly black frame, a clear payoff, no F-word, no blood.

How to write it: at speed 1.0 a question of 9-11 words takes 2.6-3.9 s, and its picture is up about 0.2-0.3 s longer. Over 3.0 s, use two
shots of one file with the same `focus`, `tighter` and `hide_subtitles`: give the first its `"seconds"`, and start the second where it ends
(`"at"` 6:16.25 for 1.6 s, then 6:17.85). It looks like one shot and counts as one here, but the pacing check counts the join as a change.
`examples/series/2026-12-26-robber-8.json` is written this way.

**What it was built on (Dec 19):**

The owner's numbers ("stayed to watch", 10 Shorts, a strong hint and not proof): the three best (Part 1 83.1 %, cops-forget-you
73.6 %, black SUV 71.5 %) all open on one unbroken 3 s shot from behind a moving car in daylight, before the result is shown, with
no payoff flash. With the flash: 51.0-59.8 %. On foot or a parked car: 48-61 %.

- **`open_on`** is a setting like the others (script, then series, then default): `"line1"` (the default) or `"payoff"`. Every
  series in series.json says `"line1"`.
- **`"payoff": true` alone no longer opens the Short.** The Short opens on line 1's own shot; the marked payoff plays where the
  script has it. Still checked there: its shot is up 1 s or more, and so is every shot of the last line (Dec 1). Not done without
  the flash: the flash itself, the hook's first word by 0.3 s, the forced end of the loop ending (the script's own `loop_ending`
  counts), and the closing shot the tool added when a script ends on its payoff (it was there so the loop would not run from the
  payoff into the flash of the same payoff). The marking's own rules (one payoff, footage, not in line 1, a time) still stop a script.
- **`"open_on": "payoff"`** brings the flash back exactly as before (payoff_flash_s, the closing shot, every payoff-first check).
  With no shot marked, it stops the script: there is nothing to open on.
- **The 3 s warning.** `--check` (on its estimated shots) and every render print `WARNING: opening: the picture cuts at X s, before
  3 s` when the first picture is up less than 3.0 s. Shots of one footage file whose seconds join (to 0.1 s) and that look the same
  (both full screen, or the same card) count as one picture: the showroom's flash at 0:45.8 runs on into line 1's 0:47.8 (4.03 s).
  A card after a full-screen shot of the same seconds is a cut. It never makes a Short NOT READY. The render writes the measure
  into log.json and opening.json as `opening_unbroken_s`. --check measures it only when it plans the shots (a script with footage,
  game audio, a series, a banner or `--opening`).
- **The pacing limit still holds:** nothing may stay up more than 3.0 s (explainer's MAX_GAP_S), so an unbroken opening is one
  shot of exactly 3.0 s ("seconds": 3.0), or shots of one file that join.
- Scripts in the repo that mark a payoff and would now open on line 1 if made again: the security car and the mystery
  (examples/series), the scooter bros and four tests Part 3 (examples), and the payoff-first and payoff-visible samples. The
  showroom asks for the flash (`"open_on": "payoff"`), so its opening is the same as v2.

## 9. A dark recording: `"brighten"` (Dec 25)

```json
{"title": "...", "brighten": 1.3, "lines": [...]}
```

A gamma lift on the footage, for a whole script: a number over 1, up to 1.6. Off by default: without it every shot is rendered as before.

- **It lifts** the recording's own picture in every kind of shot (full, tighter, lock-on, banner, framed card, compare) and its inset. Black and white
  stay where they are and only what is between comes up (`steady.lift_filter`), so the blacks don't turn grey.
- **It never touches** captions, labels, still pictures, text cards, a card's edge or a blurred backdrop.
- `--check`'s light line still measures the recording itself, before the lift. log.json says `"look": {"brighten": 1.3}`.

## What `--check` reads now

It still starts no video encode, no Ollama, no Whisper and no voice, and takes no lock ([light-check.md](light-check.md)). For a
script that uses something above, it also reads the first 1.5 s of the opening footage and the few seconds of each game-audio shot.

## Proof scripts (not for posting)

`examples/series/npc-irresponsible.json` and `examples/series/tests-atm-winch.json`. The NPC one states no facts, so it can't prove
anything yet: a Short to post needs facts you confirmed. It starts at 19.0 s because the index calls the crash itself (14.0-18.5 s)
a cutscene, and only you can approve that.

Checks: `seriestest.py` (79 with Dec 18's review fixes and Dec 19's u1-u3; 62 were: 28 of Dec 16, 19 of the review of Dec 17, 7 of Dec 17 b and c, 8 of Dec 18; [build-day-2026-12-17.md](build-day-2026-12-17.md), [build-day-2026-12-18.md](build-day-2026-12-18.md)).
