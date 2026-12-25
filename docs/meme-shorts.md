# Meme Shorts (PR 39, Nov 27)

A second kind of Short, next to the narrated ones: a funny moment from the owner's own GTA 6 footage, the game's own sound, one
static caption on top, almost no editing. `meme_short.py` is a separate mode; /launch, engine v4 and every narrated Short are
unchanged.

**Why.** The last three narrated Shorts got 203-1,241 views. The hits were physics chaos with a quick payoff (the overpass jump,
20.7K; the black SUV crash, 11.9K). A channel of funny GTA 6 character moments (`@wisebenda`, 11.2K subscribers) gets 6.9M-9.6M
views a Short with real game audio, one caption and almost no editing; the owner's frame-by-frame teardown of 12 of their Shorts
gave the rules below.

```powershell
.\.venv-tts\Scripts\python.exe meme_short.py marked                                     # YOUR marked moments -> Shorts (below)
.\.venv\Scripts\python.exe meme_short.py find --top 15                                  # suggestions only (index + bank, read only)
.\.venv-tts\Scripts\python.exe meme_short.py hear "Grand Theft Auto VI_20261121223830" 196 228   # Whisper on that window only
.\.venv\Scripts\python.exe meme_short.py check spec.json                                # rules 1-8, renders nothing
.\.venv-tts\Scripts\python.exe meme_short.py render spec.json --out C:\AI\gta\shorts\meme-<date>\<n>-<slug>
.\.venv\Scripts\python.exe memetest.py                                                  # 92 checks, about 70 s
```

Three kinds (Dec 9): **gag** (7-12 s), **dialogue** (15-24 s) and **event** (40-70 s, one escalating NPC encounter cut
from parts of a recording, below).

## Marked mode (Nov 28): you mark the moments, the pipeline only edits

Sample 1 (the GPS crash) was picked by the finder from the swearing in its dialogue, not from anything funny on screen: you
stand, get hit from behind, a guy gets out, it ends. So the finder is not trusted to judge "funny" any more; it stays as a
suggestion list. **You** mark the moments while you play, two ways, and `meme_short.py marked` cuts, captions and renders each new
one.

### Way 1: save a clip on the PS5 (best: the exact moment)

The menu names below were written from memory, not checked on a console: each step says **(check on your PS5)**.

1. Right after the funny moment, press the **Create** button, choose **Save recent gameplay**, then **Save short video clip** and
   **the last 30 seconds**. **(check on your PS5)** Since R2#6 (Nov 30) only a lone 30 s file is taken as a short clip; a
   15 s or 1 minute one goes to `import-unsure` for you to move. A "Save recent gameplay" save of 3, 5, 15 or 30
   minutes, right after the moment, goes to `marked` too (since Dec 1); a file of exactly 60:00 is a recording that hit
   the 1-hour limit and goes to `input` (Dec 1 b). The clip ends just after the moment; the tool
   looks for the moment in the clip's last 25 s.
2. After playing: open the **Media Gallery**, select the saved clips and recordings, **... > Copy to USB drive**. **(check
   on your PS5)**
3. On the laptop, plug in the stick and run **one command**: it copies what is new, each file where it goes.
   ```powershell
   .\.venv\Scripts\python.exe import_ps5.py                          # finds the stick: the drive with a PS5 folder
   .\.venv\Scripts\python.exe import_ps5.py --from C:\AI\gta\usb-drop # or a folder you copied the PS5 folder into
   .\.venv\Scripts\python.exe import_ps5.py --dry-run                # only says what it would copy where
   ```
   A full recording put in `marked` would give a junk Short of its last 25 s, so anything it can't tell goes to
   `C:\AI\gta\import-unsure\` and is listed; nothing reads that folder until you move each file to `marked` or `input`.

### The import (`import_ps5.py`, Nov 30)

- **Where each file goes:**
  - saved clips to `C:\AI\gta\marked`;
  - recordings to `C:\AI\gta\input`;
  - anything it can't tell to `C:\AI\gta\import-unsure`, listed with the reason, never guessed.
- **It only reads the stick** (or `--from`): it never deletes, renames or changes a file there. A check takes every
  file's name, size, time and SHA-256 before and after.
- **Copied once:** what it copied is kept in `C:\AI\gta\import_record.json`, written whole or not at all. A file copied
  before is skipped, even after you moved it on. A damaged record stops it before anything is copied.
- **Never half a file:** each file is copied as `<name>.importing` and renamed when the copy is whole (its size matches).
  Marked mode, bank.py, index.py and /launch read `.webm`, `.mp4`, `.mkv` and `.mov` only, so they never see a copy in
  progress.
- **Never written over:** a file already in `input`, `marked` or `import-unsure` is skipped.
- **Space first:** it checks there is room for everything, plus 2 GB, before copying anything.
- Screenshots and other files are skipped and counted. The summary lists clips, recordings, unsure, skipped and GB.

**How it tells a saved clip from a recording.** Measured on the 11 files of Nov 30 (`C:\AI\gta\usb-drop`) and the 33
already in `input`:

- The 11 lasted 1:33.7, 1:52.7, 2:04.9, 3:00.0, 4:59.6, 8:09.7, 8:42.8, 10:55.8, 15:00.0 (twice) and 30:00.0.
- None lies inside another's time, or inside a recording in `input`: none was saved while recording.
- Five sit within 0.35 s of 3, 5, 15, 15 and 30 minutes: the lengths "Save recent gameplay" saves. A recording that
  stopped at a length limit would look the same.
- None of the 33 recordings in `input` (0:40-29:14) is within 0.35 s of those lengths. The one 15 s file there (the
  14.9 s `.mp4` of Nov 19) fits a "Save short video clip".

So:

A saved length is 15, 30 or 60 s ("Save short video clip") or 3, 5, 15 or 30 min ("Save recent gameplay"), within
0.5 s. Since R2#6 (Nov 30, [fixes-2026-11-30b.md](fixes-2026-11-30b.md)) and Dec 1:

0. a file exactly 60:00 long is a **recording** and goes to `input`: a Start New Recording that stopped at the PS5's
   1-hour limit (Dec 1 b, the owner; from Dec 1 to then it was a clip in `marked`);

1. a file whose time lies inside a longer file's time is a **clip** (saved while recording) when it is a saved length,
   and **unsure** at any other length (before: a clip at any length);
2. a file 30 s long is a **clip**: the owner's PS5 saves 30 s clips since Nov 30. A lone 15 s or 60 s file is
   **unsure** (before: a clip, so a manual recording of that length went to `marked`);
3. a file 3, 5, 15 or 30 min long is a **clip** and goes to `marked`, even when another file lies inside its time:
   the owner's "Save recent gameplay" saves, taken right after a funny moment (Dec 1, the owner; marked mode looks for
   the moment in its last 25 s). From R2#6 to Dec 1 it was **unsure** (a recording that stops at its limit would be the
   same length), and before R2#6 holding another file made it a recording. 3 min is in the list because a 3:00.0 file
   came off the stick; it is not checked against the PS5's menu;
4. a file that holds another file's time is a **recording**;
5. any other file up to 61 s is **unsure** (a short recording, or a clip of a part-full buffer);
6. any other file is a **recording**.

Before it copies anything (R2#4, R2#5): two videos with one name are listed and neither is copied, and a new file is
copied only when its size and time stayed the same for 10 s and ffprobe reads its picture near its end. A file still
being copied into the folder is listed and left for the next run. ffprobe sometimes answers nothing about a whole file,
so it is asked up to 3 times before a file is called unreadable (Dec 24).

On Nov 30 that made 6 recordings, 5 unsure and no clips (by the Dec 1 rule the 5 would be clips; they were already
copied, so `import_record.json` skips them: the owner moves them by hand). The names are the time each file was saved (its end), clips
too, as far as these files can show. Read as start times, `_125610` (15:00) would hold `_130044`, but their frames at
the same moment differ (dusk on a city street, and night with a "Turn Right" prompt). Read as end times, no two of the
11 overlap. No saved clip inside a recording came off the stick yet, so that case is checked only on made-up files
(`importtest.py`).

### Way 2: write the time in `C:\AI\gta\marks.txt` (when you are recording anyway)

One line a moment: the clock time (IST, as the PS5 or your phone shows it) and a few words for yourself. With seconds if you can.

```
2026-11-28
11:47 bear attacks protesters
23:05:30 car flips off the bridge
7:05 pm truck jump into the pool
```

- **The window** is 20 s before to 5 s after the time (you note it a little late). A time with seconds gets exactly that. A time
  to the minute (`11:47`) covers its whole minute: 20 s before 11:47:00 to 5 s after 11:47:59 (my call: a minute mark anchored at
  :00 would miss a moment at :40 and cut some other spike instead). The biggest jump of sound and picture in it is taken as the
  punch, so **seconds make it exact**.
- **The day** (since Nov 30, G#6): a line with only a date (`2026-11-28`) dates the lines under it, until the next date line.
  - **Playing past midnight**: write the evening's date when you start. A time after midnight (00:00-05:59) under it is the
    **next** day once a line above it under the same date line was in the afternoon or evening (`23:30`, `7:05 pm`). As the
    first line under the date line, `00:40` can be either day, so both are tried (below).
  - **Without a date line**, a time is the latest moment with that clock time before marks.txt was saved, as it was when the
    line was first seen (so write the lines on the day, or put the date line on top). Saving marks.txt again later doesn't
    move it. A date line you write above a line that wasn't made yet **is** used by the next run (until Nov 30 it was
    ignored for good). A made line never changes.
  - A dated time later than marks.txt was saved is left out: it hadn't happened yet.
  - **A date on the line itself** (since Nov 30, GR#2): `2026-11-29 00:40 bridge crash` is that day exactly, whatever
    date line is above it. Use it when a time after midnight could be either night: picks.md gives you both lines to
    pick from. Before, nothing could say "the date line's own day" for `00:40` as the first line under it.
- **am / pm** (since Nov 30, G#7): `1:15 pm`, `1:15pm` and `13:15` are 13:15; `12:05 am` is 00:05; `12:30 pm` is 12:30 (these
  were read right before too). A time from 1:00 to 12:59 with neither (`1:15`, `11:47`) can be either half of the day.
- **When a line can mean more than one moment** (`1:15`, or `00:40` as the first line under the evening's date line), every
  reading is looked for in the recordings:
  - exactly one has a recording, and no other can still get one: it is made from that one, and picks.md says how it was read;
  - two or more have a recording: it is **not made** and is listed as **unsure** with both; write am/pm, or the day on the
    line itself, as picks.md says, and run again (until Nov 30 the first reading with a recording was taken silently);
  - one has a recording and another is after your newest recording (its recording may not be copied yet): it **waits**, and
    picks.md says so. It is never cut from the night before just because tonight's recording isn't in `input` yet;
  - one has a recording and another may be inside a file that can't be read yet (below): it **waits** for that file
    (GR#3, Nov 30: before, the file was left out, and a bare `1:15` was cut from 01:15 while 13:15's recording was still
    being copied).
- **The recording** must be in `C:\AI\gta\input`. A PS5 file name is the time the recording **ended** (when it was saved), in IST:
  checked on your files on Nov 28. Read as the start, three back-to-back pairs (`_014828`/`_015444`, `_022442`/`_023422`,
  `_035639`/`_040546`) would overlap by 450-600 s, and their frames at the overlap differ; read as the end, every gap between
  recordings is 0 s or more (`_134026` ends on the pause menu and `_135610` starts on the same menu 5 s later). The `.mp4`'s own
  creation time (19:20:08 UTC) is the 00:50:08 in its name, so the names are IST. Recording seconds = the mark - (name time - length).
- A line it can't read, a time no recording covers yet (copy the recording and run again), an unsure time (above) and a time that
  is the same moment as a saved clip are **listed with the reason**, never skipped silently. A time on a saved clip's moment is
  "the same" only once that clip is made into a Short (GR#13, Nov 30); while the clip can't be read or fails, the line waits for it.
- A dated line is read against the latest save of marks.txt; only an undated line keeps the day it was first read with (GR#4,
  Nov 30: a line dated after it was first seen stayed "later than marks.txt was saved" for good).
- **A file that can't be read** (since Nov 30, G#8): a saved clip or a recording that ffprobe can't read (still being copied, or
  broken), or whose picture or sound stops more than 1 s before the part it needs (half copied), is listed in picks.md with the
  reason and tried again by the next run. The run goes on with everything else (until Nov 30 one such file ended the whole run, or
  a half-copied clip was cut from whatever part was there). A mark in a recording that can't be read waits for it. Such a file's
  name still says when it ended, so a mark up to 4 hours before that may be in it and waits too (GR#3). Since R2#11
  (Nov 30) picks.md names the folder each such file is in (`input` or `marked`), saved clips too, and says what to do
  with one that is broken for good: copy it again, or move it out of that folder (or delete it), and run again.
  Nothing runs by itself.

### What `meme_short.py marked` does with each new clip or line

1. **Places it**: the clip's last 25 s, or the recording and window above.
2. **Finds the punch**: every 0.1 s, the picture's change between frames and the sound's level (the same measurements as rule 2),
   each against its own usual level there (robust z-scores, added); the biggest jump in the window, at its start.
3. **Hears the lines** round it (Whisper, 8 s before to 11 s after) and takes the last line that starts within 1 s before to 4 s
   after the punch and still fits (a line too long for a 12 s gag is left out, and the pick says so).
4. **Cuts it** to the rules: a gag of 7-12 s, the punch 2-6 s in (3 s when there is a choice), the hard cut 0.5-1.5 s after that
   last line (1.0 s when it fits), and a start whose first second passes rule 2 measured. When no plain cut starts alive (with no
   line after the punch, rules 1 and 7 put it 5.5-6 s in, behind a long lead-in), it uses rule 6's one replay: the main part stops
   just after the punch, then the punch again from 1 s before it for 3 s at 0.5x. Letterbox, so nothing is cropped away (change
   `layout` and `focus` in the spec for full-bleed).
5. **Captions it from what is seen**: the vision model looks at 4 frames round the punch (prompt `meme_caption_v1`, reason in
   `prompts/LOG.md`), with the lines heard given censored as context only, and writes what happens, 3 captions and a title. A
   caption with a swear word (written censored or not) or that breaks rule 3 is dropped; fewer than 3 kept are filled with stock
   ones and flagged; the first kept one is starred. The model leaves memory before anything else runs.
6. **Renders it** with every kept check (`meme_short.render`: rule 2 measured, the index's labels when the file is indexed, used
   or never-shown footage, the safety question every second, blood in the first 7 s, the sound, Whisper). A file with no index (a
   saved clip, a recording not indexed yet) is checked by the safety question alone and flagged `NOT INDEXED`: the bank's
   never-shown rule then can't run in full (a child near violence and a body with blood read the index's lines), so the flag
   asks you to look for them. Blood in the first 7 s still blocks (the safety question twice a second). Nothing is indexed.
7. **Lists everything** in `C:\AI\gta\shorts\marked-<date>\picks.md`: each Short with where it came from, the punch, what was seen
   and heard, the 3 captions (starred), the title, notes and flags, and the line to re-render it after you edit its `spec.json`;
   then every moment not made, with the reason.

The record `C:\AI\gta\marked\marked_record.json` keeps what is done: a moment that was made is never made again (a clip by its
file name, a line by its text: the same text twice is two moments, the second keyed "#2"; a date line added above a made line
doesn't make it new). Until Nov 30 a clip was keyed by its name **and size**, so the same clip copied again was made a second time
(G#8); an entry from before still counts. One that failed, is waiting or is unsure is tried again by the next run, in the same
folder. Since Nov 30 (G#8):

- **any** error in one moment's render is listed and the run goes on (before, only a few kinds were; any other ended the run);
- a render that failed after writing its file leaves it as `short.FAILED.mp4`, so it is never uploaded by mistake;
- the Short's folder is written to the record **before** its render starts, so a run stopped half way (Ctrl+C, a crash) is tried
  again in that same folder, and a `short.mp4` there that the record never called made is renamed `short.FAILED.mp4` first
  (before, the next run made the moment again in a new numbered folder, next to a finished-looking `short.mp4`);
- since GR#1 (Nov 30): Ctrl+C during a render renames that `short.mp4` at once and writes picks.md before the run stops
  (before, both waited for the next run). A moment that isn't made for any reason (its clip can't be read, its cut no longer
  fits) has a `short.mp4` left in its folder renamed too. picks.md is written whole or not at all (GR#10);
- only a problem with the whole run stops it with an ERROR: no Whisper in this Python, or the vision model not running. What is
  done stays done.

Editing a line's words makes it a new moment. If the record can't be read, the run stops with an ERROR and changes nothing (never
read as empty: that would make everything again). Marked mode writes nothing to `_used_footage.json`, `posted_topics.json`, the
bank or the index.

## The rules, and where they are checked

Each rule is a function in `meme_short.py` that returns problems ("rule N: ..."); `problems(spec)` runs them all and `render()`
refuses a spec with any. `memetest.py` has specs that must pass and specs that must fail for each one, and tiny real renders whose
frames are measured.

**The punchline is the owner's (Dec 13).** A meme's punchline is what the owner's note or the owner says it is. Never end a cut before the payoff to avoid a flag (blood, weapon wheel): include it and list the flags in the report.

1. **Length** (`length_problems`): a gag (physics or a sight gag) 7-12 s; dialogue that builds to one payoff 15-24 s; never over 30 s.
2. **First second** (`first_second_problems`): motion or an impact by 1.0 s, or the first spoken line by 0.5 s; a gag's punchline at
   0:02-0:06. The motion is declared (`motion_s`) and, since Nov 28, also **measured on the cut itself** (`measure_start`,
   `start_verdict`): every 0.1 s, the change between frames of a 96x54 gray copy and the sound's level. The first second passes
   when its busiest 0.2 s moves at least 0.5x the busy level of the rest of the Short (its 90th percentile; a replay counts,
   slowed), or when its first 0.5 s of sound comes within 3 dB of the rest's loud level (90th percentile). A still, quiet start
   stops a production render before anything is encoded ("rule 2 (measured)"). The old flag compared the first second with the
   bank's raw series, which are clip.py's z-scores cut at 0 below the median, so their median was 0 (0.0 and 0.01 on the
   samples) and it could never fire. The 90th percentile, not the 75th: in a 7 s gag the punch fills less than a quarter of the
   rest, so the 75th sat on the lead-in and a still start looked as busy as the rest. On the owner's footage: sample 1 changes
   20.24 (needs 6.05); sample 2's picture is still (2.61, needs 8.38) but its line at 0.4 s makes it -26.3 dB (needs -27.9); the
   bear recording at 4:30-4:40, where Jason stands still by the truck for 2.5 s, is 0.96 (needs 6.32) and -32.1 dB (needs
   -20.5), and is refused. Of eight other 10 s cuts where clip.py's loudness and picture change are both under the recording's
   median for 1.5 s, three are refused (a bar talk with little movement, looked at; two stretches of `_051818`, not looked
   at) and five pass.
3. **Caption** (`caption_problems`, `caption_rule_problems`, `ass_document`, `measure_caption`): exactly 3 options with one starred;
   2-6 words, up to 10 only for "<Subject> tried <X> and this happens..."; never "Watch the X" or "Can you X?"; swears written
   censored (`censor()`: fkng, sht, btch); no trailer names (only Jason and Lucia) and no story words (truth.py's lists); one swap at
   most, after the punchline; shown from 0.00 s to past the last frame (an event ending on the last frame can miss it), the swap at the
   same centisecond on both sides. White Arial Bold, a 4 px black outline, no shadow, BorderStyle 1 (3 would be a box), the middle at
   y 346 (18 %) full-bleed, the middle of the top bar when letterboxed. libass was checked to select Arial-BoldMT. After a render the
   caption layer alone is drawn over black and measured on its first and last frames and both sides of the swap (frames picked by
   number: a seek by time landed a frame off and missed the last one).
4. **Layout** (`layout_problems`, `geometry`): `full` (a 9:16 crop centred on the subject's `focus`, kept inside the picture) or
   `letterbox` (the 16:9 picture 1080x608 at y 656, black bars). Anything else, a blurred background included, is refused.
5. **Sound** (`audio_problems`, `key_problems`, `mix_sound`; since Nov 28 the game's sound is cut to the same whole frames as
   the picture: cut to the seconds, it ended first whenever a length rounded up to a frame, and the final mux's `-shortest`
   dropped the last frames the B-frames held back, 4 of 335 on marked mode's first saved clip): no voice, script or narration key is accepted; the game's sound is brought
   to -14 LUFS by explainer's `normalise` and through `safety.guard_true_peak`; the measured file must be within 1 LU and under
   -1 dBTP. An optional music bed (off unless `"music"` names a file in `C:\AI\gta\music`) sits 12 dB under the game between lines and
   20 dB under it while a heard line plays, with 0.15 s ramps.
6. **Edits** (`edit_problems`, `key_problems`, `graph`): none by default. At most one: a punch-in of 1.20-1.35x toward the subject,
   starting 0.5 s before to 0.2 s after the punchline, for 1-2 s; or one replay that jumps back 0.5-1 s, plays 2-3.5 s at 0.5x (its sound
   an octave down) and comes 0.2-1.5 s after the punchline. Keys for whooshes, booms, sound effects, arrows, freezes, inserts, shakes,
   flashes or a second edit are refused.
7. **Ending** (`ending_problems`): the last frame 0.5-1.5 s after the punchline or the last reaction line (with a replay, after the
   replay's own punchline). End cards, pills, subscribe and loops are refused.
8. **Title** (`title_problems`): 2-12 words, at most 60 characters, no hashtag, no @handle, censored, no emoji, no trailer name or story
   word, never "Watch the" / "Can you".

**Kept from the repo (rule 9)**, `footage_problems` and `vision_checks`, production renders only: the footage is clean in the index
(no cutscene, menu, phone or loading screen within 0.5 s, `footage_short.clean`; since Nov 28 the owner's
`approved_side_encounter` lets the index's "cutscene" label through for that spec only, never a menu, phone or loading
screen); it overlaps nothing in `_used_footage.json` (posted,
rendered or rejected) and nothing the bank may never show; the vision model's safety question (safety_v3, once a second, with its own
cache in the Short's folder so the library's cache is left alone) blocks a phone, menu, map, loading screen or cutscene and anything
`safety.never_shown` finds; blood in the first 7 s (twice a second, and the index's own lines) blocks; subtitles and blood after 7 s
are flags. The model is unloaded before ffmpeg and Whisper run. Whisper hears the finished Short: swearing in the game's sound is
allowed and always flagged.

**Calls made.** "a", "an" and "the" don't count towards the words: the owner's own example "Jason Became a Gorilla for a Sec" is 7
words with them and the rule says 2-6. No emoji in v1: Pillow isn't installed and no new packages are allowed, so any emoji or symbol
is refused (never an empty box). Meme mode writes `meme.json`, never `render.json` (launch.py reads every render.json under the shorts
folder), and writes nothing to `_used_footage.json`, `posted_topics.json`, the bank or the index.

## The event kind (Dec 9): one escalating NPC encounter, 40-70 s

**Why.** Most of the owner's free play is funny NPC encounters that run 30-70 s, and a gag or dialogue meme can't hold
one (30 s at most, one edit). A reference Short (72 s) shows one encounter with the game's own lines, a 1 s flash of the
payoff at 0:00, a slow-mo replay on the payoff and the dull stretches cut. The owner decided on Dec 9 to add it as a third
kind. Gag and dialogue keep their 8 rules exactly:

- every memetest check from before is unchanged and passes;
- on Dec 9, main's `meme_short.py` was loaded next to the new one and given the same 44 specs (the 6 in `examples\meme`
  and memetest's gag and dialogue specs, good and bad);
- they gave the same problems, timeline, filter graph, captions, heard lines, footage and vision checks, and the same
  ffmpeg arguments from `render`;
- the only difference is the message for a kind that is neither gag nor dialogue, which now names "event" too.

Its copyrighted music and reaction clips are not allowed here. The plan: [event-memes-plan.md](event-memes-plan.md).

**The spec.** The same keys as a gag, plus `parts` and `cold_open`, in recording seconds:

```json
{"recording": "Grand Theft Auto VI_20261208132619", "kind": "event", "from_s": 47.0, "to_s": 94.0,
 "parts": [{"from_s": 47.0, "to_s": 60.0},
           {"from_s": 60.0, "to_s": 75.0, "speed": 3},
           {"from_s": 75.0, "to_s": 82.0},
           {"from_s": 79.5, "to_s": 81.5, "speed": 0.5, "replay": true},
           {"from_s": 82.0, "to_s": 94.0}],
 "cold_open": {"from_s": 80.0, "to_s": 81.0},
 "motion_s": 80.2, "punchline_s": 80.0, "reaction_end_s": 93.0,
 "heard": [{"from_s": 80.0, "to_s": 82.5, "text": "..."}, {"from_s": 88.0, "to_s": 93.0, "text": "..."}],
 "layout": "letterbox", "focus": [0.5, 0.5],
 "captions": ["From rude to begging real quick", "He really said please", "The winch fixed his attitude"], "star": 0,
 "swap": null, "edit": null, "music": null, "title": "He went from rude to begging"}
```

That is 42.0 s:

- the flip as a 1 s cold open;
- 13 s of insults at 1x;
- 15 s of towing at 3x (5 s, silent);
- the flip at 1x;
- the flip again at 0.5x (4 s);
- the begging, cut 1 s after the last "Please".

The whole spec is `docs/event-example-2026-12-09.json` (below).

**The limits (`event_problems`):**

- **Length:** 40-70 s in the Short, its own hard cap. `HARD_CAP_S` stays 30 for gag and dialogue.
- **`parts`:** in time order, never overlapping (touching, or a cut stretch between two, is fine). Each part:
  - `speed`: 1 (the default), 0.5 (slow-mo) or 2-4 (fast-forward);
  - `zoom`: 1.0 (the default) to 1.35, toward `focus`, for the whole part; `focus` is needed even when letterboxed;
  - `hold_s`: 0 (the default) to 1.0, a freeze on the part's last frame.

  A part plays whole frames rounded down, so it never shows a frame past its own `to_s`.
- **The replay:** at most one part with `"replay": true`. It plays at 0.5x and re-shows seconds the parts before it
  showed, some of them the part just before it's (the seconds that just played).
- **`cold_open`:** optional, 0.5-1.5 s, shown at 0:00 at 1x with its sound. Its seconds must be shown again later by a 1x
  or 0.5x part (the payoff in full).
- **`from_s` and `to_s`:** the first part's start and the last part's end. bank.py locks `from_s`-`to_s` when you post, so
  every part, the cold open and the replay are locked with no change to bank.py. The stretches cut between parts are
  locked too: claiming more is safe, missing some is not.
- **`edit`:** null. An event's edits are its parts.

**Sound:**

- a 1x part keeps the game's sound;
- a slow part's sound is slowed an octave down, as the gag's replay is;
- a fast part is silent, and may never cover a line in `heard` (rule 5);
- a freeze is silent;
- the music bed (optional, as before) ducks under every showing of a line: the cold open, slow parts and the replay.

**Rules that hold, in the Short's own seconds:**

- **Rule 2:** motion or an impact by 1.0 s, or a line by 0.5 s. A `motion_s` inside the cold open counts at 0:00. It is
  also measured on the footage, with fast parts and freezes counted as silent.
- **Rule 3:** the caption, and the swap after the payoff's own showing.
- **Rule 4:** the layout.
- **Rule 5:** the sound.
- **Rule 7:** the hard cut 0.5-1.5 s after the last showing of the punchline (the replay's) or of `reaction_end_s`.
- **Rule 8:** the title.

Rule 1's gag and dialogue lengths, rule 6's one edit and a gag's 2-6 s punchline are for gag and dialogue only.

**Rule 9 (safety) over every second shown:**

- the index is clean, and nothing is used, posted, rejected or never-shown, in each stretch the Short shows;
- the safety question looks once a second at those stretches, not at a stretch cut between parts;
- the never-shown rule pairs a child and shooting across parts;
- no blood in the first 7 s: the cold open (often the violent payoff) and then the parts at their speeds.

Swearing in the game's sound is still allowed and flagged.

**The record:**

- `meme.json` keeps the spec and `"shown"`: each piece's own seconds.
- `bank.py posted FOLDER` locks `from_s`-`to_s`, which holds them all. memetest checks this on a real event's meme.json,
  including a last 4x part that is not a whole number of frames.
- **Expect a WARNING when you post an event.** bank.py warns about any entry that locks more than 45 s
  (`footage_short.LOCK_WARN_S`: "one Short is 15-39 s"), and an event locks more than that. The example locks 47 s;
  one with a long 4x tow can lock well over 100 s. Nothing is refused, so the footage is locked. The warning comes back
  after every later post while that entry is there. Making it quiet for events means changing footage_short.py, which
  this branch doesn't touch: your call.

**Making one:** the same commands as a gag.

```powershell
.\.venv-tts\Scripts\python.exe meme_short.py hear "Grand Theft Auto VI_20261208132619" 45 96   # needs the index
.\.venv\Scripts\python.exe meme_short.py check docs\event-example-2026-12-09.json
.\.venv-tts\Scripts\python.exe meme_short.py render SPEC.json --out C:\AI\gta\shorts\meme-<date>\<n>-<slug>
```

**The example of Dec 9 (owner's eye only).** The spec is `docs/event-example-2026-12-09.json`, the winched driver who begs
in `_20261208132619`.

- **Why that candidate:** the other two were not taken.
  - The "trained to kill" road rage (`_20261205230327`) is in `import-unsure`, which nothing reads until you sort it.
  - The bikini fight (`_20261206145657`) has Jason punching a woman and a knife.
- **What ran:**
  - `meme_short.py hear` stopped: `ERROR: no index for Grand Theft Auto VI_20261208132619
    (C:\AI\gta\library\Grand Theft Auto VI_20261208132619\index.json); meme mode reads the index, it never makes one`.
    So every time in the spec was read off the Dec 8 scout's 5 s contact sheet, not heard.
  - `check` says OK.
  - The render (into `C:\AI\gta\review\2026-12-09\event-test`, which has a `NOT-POSTABLE.txt`) passed rule 2 measured on
    the real footage and the footage checks. It then stopped at the safety question because Ollama was not running:
    `vlm.VlmError: Ollama is not reachable at http://localhost:11434 (... actively refused it); start Ollama or use
    --vlm off`.
- **To finish it:**
  1. Index the recording (Ollama running):
     `.\.venv\Scripts\python.exe index.py "C:\AI\gta\input\Grand Theft Auto VI_20261208132619.webm" --profile gta6`.
  2. Run `hear` on 45-96 s and fix `heard`, the parts, `punchline_s` and `reaction_end_s` from what it hears and the
     frames. The tow at 60-75 s is fast only on the guess that nobody speaks there.
  3. `check`, then render into `event-test` again.

## Candidates of Nov 27 (step 2)

`meme_short.py find` read all 23 GTA 6 indexes, the bank's never-shown list and `_used_footage.json` (38 hits). The finder has no
"crash" kind, so the bank's three unused 3/3 crashes were added by hand. Each candidate below was looked at on the index's frame
sheets, the best on half-second strips; Whisper ran on three windows only. Best first:

1. `_20261121164843` 15:43-15:55 (943.6-955.5). The black SUV follows the GPS's "Turn Right ... 0 ft" straight into a silver car at an
   intersection; on the crash camera the other driver gets out: "Hey yo! What the f, man? My f-ing ride, bruh! Damn!" A physics
   payoff plus an NPC reaction. High.
2. `_20261121223830` 3:20-3:42 (200.6-222.5). Bear protesters ("FREE THE BEAR!!") block an Animal Services truck: "This driver is
   trying to deliver an enslaved bear directly into the hands of sadistic zoo owners." Driver: "I didn't do sh*t! I'm just doing my
   job. It's a f-in' bear! What am I gonna do here? Let it out?" Protester: "You are oppressing our sister of the north's right to
   roam!" Absurd dialogue building to one line. High (a side encounter with prompts: it may be a mission).
3. `_20261119134026` 12:02-12:10 (722.5-730.3). Jason walks up to beach guys, throws his drink, drops one ("Hey, hey! Get off me!") and
   the game pops "Extremely violent behavior will contribute toward a psycho criminal profile". Medium-high. **Blocked** at render by
   the kept safety question: "phone on screen at 12:02-12:06" (a beach guy holds up his phone to film; the check is meant for the
   phone's own screen). Not overridden. The weapon wheel opens at 12:01 and 12:11, so the window can't move.
4. `_20261119025552` 4:50-5:02 (290-302). The red pickup on "U-Turn Left 0 ft" takes the crossover, spins and hits a black SUV, then
   drives on. Medium; the same GPS joke as 1.
5. `_20261119051818` 8:44-8:57 (524-537). A diver after the shark scare: "This is a thousand percent your fault, Dobbs. Let me on that
   f-in' boat! Out! I want out!" Medium; mission, a name and a swear burned into the subtitles, the weapon wheel at 8:48.
6. `_20261119035639` 7:02-7:14 (422-434). "Wait, hold on! I'm goin' there now, I just got lost!" / "Shut the f up. You f-ing stood us up,
   boy!" Medium-low; mission, two swears burned in.
7. `_20261119135610` 9:06-9:22 (546-562). Jason pulls a driver out of a pickup in a parking lot at sunset and drives off. Low: a plain
   carjack.
8. `_20261121164843` 23:43-23:59 (1423-1439). A blue convertible, door open, T-bones a car at an intersection. Medium physics, no joke.
9. `_20261119014828` 10:46-10:56. Parked by a man with a dog: "No, no, I am sorry, that house is a goddamn revolving door." Low.
10. `_20261119134026` 10:28-10:52. Jason walks a dog on the beach; a man takes a photo. Low.
11. `_20261120162122` 6:28-6:44. Two men argue by a truck (index line only, not viewed). Low.
12. `_20261121164843` 3:04-3:20. A store clerk held up at gunpoint. Low (a gun from the first frame).
13. `_20261119022442` 7:38-7:50. The player threatens a man on the ground and he runs (index line only). Low.
14. `_20261120175255` 0:02-0:26. A red truck stuck in dense forest, then the player falls ("Ugh..."). Out: 15.0-25.8 s is in
    `_used_footage.json` and the next stretch is a never-use one.
15. `_20261120162122` 0:48-2:54. Nightclub dancing. Low: long, little happens.

Not taken: the alley fight (`_20261119022442` 13:06) lies inside never-shown `1119-022442-0779` (a body and blood); "a man attacks a
woman" (`_20261119134026` 9:42) is not a joke.

## Samples of Nov 27 (step 3)

In `C:\AI\gta\shorts\meme-2026-11-27\<n>-<slug>\`: `short.mp4`, `captions.txt` (3 options, the starred one marked `*`), `title.txt`,
`meme.json` (the spec, the timeline, the sound, the measurements, the safety looks and the flags). The specs are in `examples\meme\`.
Each render ran every kept check (the index, the used footage, the safety question with 7-10 new looks, Whisper); the first and last
frames of each were looked at.

| folder | length | layout | edit | caption (starred) | LUFS / dBTP | flags |
|---|---|---|---|---|---|---|
| `1-the-gps-said-turn-right` | 11.9 s gag | letterbox | none | **The GPS said turn right** | -14.19 / -1.5 (limited from -0.8) | swearing in the game sound at 3.8, 4.5, 7.1, 9.0 s |
| `1b-the-gps-said-turn-right-music` | 11.9 s gag | letterbox | none, music bed on | the same | -14.21 / -1.5 | the same |
| `2-free-the-bear` | 21.9 s dialogue | letterbox | none | **"Free the bear"** | -14.2 / -1.1 | swearing at 5.6, 7.8 s; game subtitles all through (they say "sh*t", "f-in'", "a*s") |
| `3-just-another-day-for-jason` | not rendered | | | | | BLOCKED by the safety question (see candidate 3) |

- Every caption measured in the top bar (1: y 265-402, 2: y 303-351; the bar ends at 656) on the first and last frames.
- **The music bed (1b)**, `Future - Anno Domini Beats.mp3`, picked without listening (no way to judge a track's mood here). Subtracting
  render 1 from 1b leaves about -27.7 LUFS before the crash and -31.7 LUFS under the reaction lines, against -12.3 and -15.4 for the
  game sound: roughly 15-16 dB under it. That method leaves some game sound in, so read it as approximate. The levels are set against
  the game's average loudness, not its loudness at that moment.
- **Short 2's ending**: the protester starts his next line ("Come on! They'll spend a fortune...") straight after the payoff, so any cut
  0.5-1.5 s after it hears "Come on!" and shows the next subtitle on the last frames. Whisper also didn't hear the first line ("This
  driver is trying to deliver an enslaved bear ...") under the chanting; its time (201.0 s) comes from the subtitle frames.
- Short 1's GPS box is small in the letterbox (about 170 px wide); the caption says the joke.

## The bear, checked (Nov 28)

Sample 2 (`2-free-the-bear`) ends on a protester's line. The known punchline of this street encounter is that the protesters get
the polar bear freed and it attacks them, so `_20261121223830` was checked from 3:42 to its end, 6:11.8 (there is no 6:12-7:00):
Whisper on 3:38-6:12, then the vision model (`qwen3-vl:4b-instruct`) one frame a second in 4 s sheets ("is a bear, an open truck
door, an animal attacking or a vehicle hitting a person in view?"), then every half second by eye from 3:42 to 4:48. **No bear is
ever freed or seen, and nothing attacks anyone.** What happens instead:

- 3:42-4:16: Jason and two protesters work at the back doors of the Animal Services truck; the doors stay shut ("they used this
  liberation-proof lock. Do you know how to open one of those?").
- 4:17-4:29: at the cab, the game offers two choices on screen, **RUN THEM OVER** and **OPEN THE DOORS**; "Does anyone have any
  explosives or something? But only ones that don't produce carbon gas!"; "Come on, you thinking about it? Run 'em over."
- 4:30-4:33: the driver: "Yeah, f- it! I can't get fired over this. I'm goin'!" Jason walks back to his red car.
- 4:34-4:38: behind him, the truck drives through the protesters: "Oh f-! He just ran over Mason!" (small, in the background).
  The protesters scatter; 4:44 "Sh-! Dodos down! Abort the plan!"; Jason drives away.
- 4:42-6:12: driving, the phone (texting Lucia, never usable), a cabin, a cutscene at 6:03.

The freed-bear ending is the **OPEN THE DOORS** branch, which this play did not take, so no 2b was rendered. The vision model
said "doors open" once (3:42; the frames show them shut) and put the run-over on Jason's car (it is the truck): its lines were
read against the frames, not trusted alone. The checking script and its answers are not kept in the repo (a one-off).
