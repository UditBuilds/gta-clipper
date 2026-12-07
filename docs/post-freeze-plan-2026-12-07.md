# Post-freeze editing plan (written Dec 7, 2026, for after about Dec 15)

This is a read-only study. Nothing in the code changed. It compares what the tools can do today with two reference
Shorts, and plans the smallest changes for after the build freeze. Every change below waits for the owner's yes.

The two reference Shorts are described from the owner's brief of Dec 7. I didn't watch them.

## Where we stand: Part 1 against the references

**Part 1** is "5 Things I TESTED in GTA 6 Part 1", posted Dec 7. These numbers come from the Short's own `log.json` and
`pacing.txt` in `C:\AI\gta\shorts\2026-12-07-5-things-i-tested-in-gta-6-part-1`:

- 37.7 s long, 144 words, voice am_puck.
- 21 visual changes: 5.6 every 10 s, about one cut every 1.8 s. The longest gap is 2.3 s.
- Five items. The lines start at 0.0, 6.6, 13.7, 20.4 and 26.9 s, so each item gets about 6.6 s; the last gets 10.7 s.
- Lines 3-5 open with "But if you", "If you" and "And if you". The first word comes in the first 0.2 s.
- Sound: a whoosh at 6.6, 13.7, 20.4 and 26.9 s (each new line), and no hits.
  - Music: "Twin Lynches - Density & Time", picked automatically from the 3 tracks in `C:\AI\gta\music`.
  - It played at `music_volume` 1.0, which puts it 16 LU under the voice. It rose in the pauses for only 0.69 s in all.
- Captions: v4 (2-3 white words a line with accents, at y 1260). There was no open card and no banner.

**AmarOnly, "Hidden Secrets Found On GTA 6 Part 7"** (1.84M views):

- Talking from 0.2 s.
- 5 items of about 12 s each, chained with "But if you…".
- A cut about every 2.2 s.
- A whoosh or hit on every item switch, over a hip-hop beat.
- One bold word at a time, mid-screen.
- A title banner on top from 0 to 10 s.

**Veese, "Madness"** (279K views, 3.2K subscribers):

- One NPC event that keeps escalating over 65 s.
- Punch zooms and slow-mo on the hits.
- Dull driving fast-forwarded.
- Reaction stills.
- A fixed caption on top.

**What this shows:**

- We already match AmarOnly on cut pace, talking from 0.2 s and the "But if you…" chain.
- Our items are about half as long: 6.6 s against 12 s. Each payoff gets less time on screen.
- The clearest gaps are the banner, how loud the sound is, and payoffs that are too small or too short to read.

**Part 1's four problems, and where each comes from:**

1. **No banner.** The `banner` beat takes 1-3 words for 1.5 s. "5 THINGS I TESTED" is four words. See (a).
2. **The wanted star and the money counter are tiny, even in a 16:9 card.**
   - The card shows the 1920 px frame about 880 px wide, so the frame is at less than half size.
   - The stars sit at x 1691-1872, y about 44 (memory: gta6-hud-layout), about 30 px each, so they come out about 14 px.
   - A full-screen shot aimed right shows them at 1.78x, but at y 70-140 on screen. That is under the top 380 px
     Shorts covers. See (d).
3. **The ATM rip is just outside the 9:16 crop** (line 5, shot at 0:25.5 of _144345, focus 0.64).
   - The Dec 6 scout had flagged it: "00:26-00:29 ATM is just right of 9:16 center crop" (`scout.md`).
   - `focus`, `pan` and a 16:9 `card` already exist, so this is a process gap more than a code gap.
   - The fix is a frame check with the 9:16 crop lines drawn, at the shot's own seconds, before the script is written.
     See (g).
4. **The second car is on screen for only 0.2 s.**
   - The shot ends at 1:13.09 because a swearing subtitle starts at 1:13.18 (facts.json, own-atm-winch-cash-boxes).
   - A longer shot can't fix this, because it would show the subtitle.
   - A freeze on the last clean frame, or slow-mo of 1:12.6-1:13.09, can. See (e).

## The seven gaps

All file:function references are to the code on Dec 7.

**Shared by every change below:** `explainer.py` (and `assemble.py` for captions) is also code that the frozen /launch
path uses. So:

- Every test plan here includes `run_tests.py --quick --frozen`, as well as `--only explainertest shorttest`.
- Every new look is first rendered with `make_short.py --review` (NOT-POSTABLE) next to the old one, for the owner's eye.

### a. A title banner of up to 5 words that stays on top for about 0-8 s

- **Where:**
  - `explainer.py: parse_beat` (the banner beat, `BANNER_WORDS, ..., BANNER_S`).
  - `banner_events`, `overlay_events`, `card_events` / `open_card_events`.
  - `load_script` (`SCRIPT_KEYS`).
- **Today:**
  - The `banner` beat is a pill of 1-3 words at y 800, up for 1.5 s, on one shot only.
  - `open_card` is a title card of up to 3 lines, up for 2.0 s at y 650.
  - Nothing stays up across shots.
  - The owner's first-seconds rules allow an open card of at most 5 words, small, at the top of the safe area (memory:
    first-seconds-rules).
- **Smallest change:**
  - A new script key, `"top_banner": {"text": "5 THINGS I TESTED", "until_s": 8}`, drawn with `label_events` (the
    pill we already have) from 0.0 s to `until_s`.
  - It sits just under the 380 px Shorts covers, at about y 400-500.
  - It holds 1-5 words and must fit `SAFE_WIDTH`.
  - While it is up, every other overlay treats its bottom edge as the top of the safe area:
    - a shot's top label, a lock-on tag, a framed card's top edge;
    - a 1:1 or 4:5 card's top is at about y 510, and a 16:9 card's at about y 710.
  - A clash is a ScriptError, not a warning.
- **Risk:**
  - It covers the top of the footage for 8 s, which is where the HUD stars are, so it clashes with (d) in the first
    8 s.
  - It is a 5th text element in the first seconds, next to v4 captions, labels and the pacing rules.
  - It needs a rule against saying the same word in the banner and the captions; the Nov 24 rule is "no caption
    repeats an open-card word".
- **Test:**
  - explainertest:
    - the banner stays inside the safe area at its pop's peak;
    - it is up from frame 0 to `until_s`;
    - a top label or a framed card under it is refused;
    - 6 or more words are refused.
  - shorttest: make_short passes it through.
  - Then one `--review` render of Part 1's script with the banner.
- **Size:** M.

### b. A caption option: one bold word at a time, mid-screen (v4 stays the default)

- **Where:**
  - `explainer.py: word_events` (`CAPTION_STYLES`, `WORD_Y`, `CAPTION_BANDS`).
  - `render` (the caption branch).
  - `assemble.py: caption_events` (v4's accent colours).
- **Today:**
  - `"caption_style": "word"` already exists and make_short passes it through.
  - It shows one Lilita One word at a time, popping in, yellow with a thick black outline (tagged words stay cyan or
    red), at y 1260, not mid-screen.
  - v4 (white with 1-2 accent words) is the owner's choice since Nov 26 and stays the default.
- **Smallest change:**
  - A script key `"caption_y": "middle"` for the word style that moves `WORD_Y` to about 960, plus a v4 colour option:
    white, with the accent words yellow or cyan.
  - `CAPTION_BANDS` becomes per-position.
- **Risk:**
  - Mid-screen is where the framed card's middle is (`CARD_MIDDLE_Y` 960) and where the lock-on aims (`LOCK_TARGET_Y`
    815).
  - The word would sit on the subject of most full-screen shots, because `focus` centres the subject.
  - A compare beat already moves word captions to its seam, so that case is handled.
  - No code change is needed to try "word" at y 1260 in a `--review` render first.
- **Test:**
  - explainertest: `text_stays_in_the_safe_area` for the new y, labels and lock-on tags keep clear of the middle band,
    and the compare seam still wins.
  - A `--review` render with "word" at 1260, then at 960.
- **Size:** S (position and colour only).

### c. Sound: a whoosh or hit on each new line, and the music level

- **Where:**
  - `explainer.py: plan_sfx`, `sfx_track`, `whoosh`, `hit` (`WHOOSH_DB` -14.5, `HIT_DB` -15.0, `SFX_SPACING_S`).
  - `music_bed` (`MUSIC_LUFS` -30, `GAP_LIFT_DB` 4, `MAX_MUSIC_VOLUME` 2.0).
  - `pick_music`.
  - Engine v4's `assemble.py: cut_sfx` (a whoosh on every cut) is the model to copy.
- **Today:**
  - Each new line already gets a whoosh: 4 in Part 1, one on each item switch.
  - A hit plays only when a card, a snippet or a banner appears. No other cut gets a sound.
  - The whoosh is soft: made from noise, cut above 8 kHz, and measured to sit under the voice.
  - The music sits 16 LU under the voice at `music_volume` 1.0 (the Dec 1 Short and Part 1 both used 1.0).
  - `music_volume` goes up to 2.0, which is 6 dB louder and 10 LU under the voice. That is a script setting, not a code
    change.
  - There are 3 tracks to pick from and no hip-hop beat. Nothing lines cuts up with the beat.
- **Smallest change:**
  1. No code: try `"music_volume": 1.6` (about 12 LU under the voice) and 2.0 in two `--review` renders. The owner
     picks by ear.
  2. Code: a script key `"sfx": "lines+hit"` that adds a hit on top of the whoosh on each line start. A further option
     puts a whoosh on every cut, as v4's `cut_sfx` does.
- **Risk:**
  - Louder music can cover consonants: Kokoro's "Can you" is already heard as "and you" (memory:
    prescreen-lines-with-whisper).
  - Run `speech.words` on the mix, not only the voice.
  - A sound on every cut, about one every 1.8 s, may tire the ear.
  - New music needs tracks with a licence for commercial use that the owner chooses. Nothing is downloaded without the
    owner's yes.
  - Lining cuts up with the beat needs beat detection, which is a large job and not proposed now.
- **Test:**
  - explainertest's sound-level checks (the sfx measured under the voice) stay as they are.
  - New checks:
    - a hit lands on each line start but the first;
    - nothing plays on frame 0;
    - spacing is still kept.
  - Whisper the finished mix for the hook's first words.
- **Size:** S.

### d. A zoom beat that crops a small region of the 16:9 frame and scales it up

- **Where:**
  - `explainer.py: crop_box` (what part of the picture a shot shows) and `framed_graph` (the card's
    `crop=w:h:x:y,scale=`).
  - `parse_beat` / `BEAT_KEYS`.
  - `place_lock` and `lock_video_filter` (the lock-on).
  - `make_short.py: pick_view` (picks.jpg uses the same crop).
- **Today:**
  - The `lockon` beat draws a red box on a region and zooms toward it, but only up to `LOCK_ZOOM_MAX` 1.6x.
  - The region must fit inside the 9:16 crop and be brought inside the safe area. A region at the very top of the
    frame (the stars at y about 44) fails with "too near the picture's top".
  - A `card` beat with `card_aspect` "16:9" shows the whole frame, at less than half size.
- **Smallest change:**
  - A `"region": [x, y, w, h]` key on the `card` beat, in the picture's own pixels.
  - `crop_box` returns that region, widened to the card's aspect and kept inside the picture, instead of the crop
    centred on `focus`. `framed_graph` already scales whatever `crop_box` gives into the card.
  - The card's label works as it does today.
  - Example: the star row, x 1600-1900, y 0-169 (a 300x169 region at 16:9), becomes about 880 px wide, 2.9x.
    The stars come out about 88 px.
  - A floor on the region's width keeps it from turning to mush: no more than about 4x.
- **Risk:**
  - Blur: the PS5 footage is 1080p, so 3-4x is soft and 7x of a single 30 px icon is mush.
  - The HUD moves between recordings, because icons come and go. The region has to be checked on the shot's own frames.
  - The bank's footage locks and the safety checks use the whole seconds, not the region, so nothing changes there.
- **Test:**
  - explainertest:
    - a region is cropped and scaled exactly (compare one frame against an ffmpeg crop);
    - a region outside the picture, or over 4x, is refused;
    - the old cards render byte-identical without `region`.
  - A `--review` render of Part 1's line 4 (the star) and line 5 (the counter).
- **Size:** M.

### e. A slow-mo or short freeze on a payoff moment

- **Where:**
  - `explainer.py: plan_videos` (each slot's start, and `follows`), `picture_input` (`-ss`/`-t`), `video_filter` and
    `framed_graph` (both already end in `tpad=stop=-1:stop_mode=clone`, which holds the last frame).
  - `game_bed` (the footage's own sound), `pacing_report`.
  - `make_short.py: shown_sources`, `gameplay_checks` (which seconds a shot shows, for locks and safety).
  - Engine v4 already has the idea: `cutplan.py: with_replay` (`REPLAY_SPEED` 0.5) and `assemble.py: game_track` (the
    slowed sound, an octave down).
- **Today:**
  - The live narrated path, make_short to explainer, plays every video at 1x.
  - Slow-mo exists only in /launch's engine v4 (frozen) and as meme mode's one 0.5x replay.
  - No freeze anywhere: meme rule 6 bans freeze frames in meme Shorts.
- **Smallest change:** two beat keys on `full` and `card`.
  - `"speed": 0.5`: `setpts=2*PTS` before `fps`, so the shot uses half the seconds of footage.
  - `"hold_s": 0.6`: the input is cut 0.6 s short, and the `tpad` clone already holds the last frame for the rest.
  - `shown_sources` reports the seconds really shown: shorter for slow-mo, and the held frame's own second.
  - `follows` uses those seconds.
  - A slowed shot with `"sound": true` slows its sound as `assemble.game_track` does. A held one is silent.
- **Risk:**
  - The seconds really shown are what the locks, the never-shown list, the swearing check and the "approved" spans
    measure.
  - If `shown_sources` gets them wrong, a lock or safety check misses footage, or claims footage that wasn't shown.
    Claiming more is safe; missing some is not.
  - The pacing checker has to decide whether a freeze counts as a change; it should not.
  - The loop ending's bounce maths assumes 1x.
- **Test:**
  - explainertest:
    - a 0.5x shot of N frames reads N/2 frames of footage;
    - a hold repeats the exact last frame;
    - sound off or slowed.
  - shorttest: `gameplay_checks` and bank's `narrated_entry` lock the right seconds for both.
  - banktest: posting a slowed Short locks its real span.
  - A `--review` render of Part 1's line 5 with the second car held 0.6 s at 1:13.09.
- **Size:** M.

### f. Meme Shorts: punch zoom, slow-mo hit, fast-forward, reaction still, and length

- **Where:**
  - `meme_short.py: graph` (the filter graph: one window from `from_s` to `to_s`, an optional punch part, an optional
    replay appended).
  - `edit_problems`, `timeline`, `length_problems`.
  - `KINDS` (gag 7-12 s, dialogue 15-24 s), `HARD_CAP_S` 30.
  - `meme_marked.py` (looks for the moment in a saved clip's last 25 s).
- **Can do today:**
  - **One** edit: either one punch-in (1.20-1.35x toward the subject at the punchline, for 1-2 s) or one replay (back
    0.5-1 s, at 0.5x, for 2-3.5 s, with the sound slowed).
  - A fixed caption on top, with one swap allowed.
  - The game's own sound, and an optional music bed.
- **Missing:**
  - More than one punch zoom.
  - Slow-mo on the hit in place (today's slow-mo is only a replay after it).
  - Fast-forward of dull seconds (and what the sound does then).
  - Reaction stills (freeze frames).
  - Any length over 30 s.
- **Why they are missing:** these are not bugs. They are the owner's own rules from the Nov 27 teardown of 12
  @wisebenda Shorts (6.9-9.6M views each):
  - rule 1: a gag is 7-12 s, dialogue 15-24 s, never over 30 s;
  - rule 6: at most one edit, and no whooshes, booms, arrows, inserts or freeze frames.

  Veese's 65 s escalating event (279K views on 3.2K subscribers) is a different kind of Short. CLAUDE.md forbids
  widening a tolerance, so memetest's checks for gag and dialogue stay as they are.
- **Smallest change, if the owner says yes:** a third kind, `"kind": "event"`, with its own rules and checks.
  - 40-70 s long.
  - A list of `"parts"`: `[{"from_s", "to_s", "speed": 1 | 0.5 | 2-4, "zoom": 1-1.35, "hold_s"}]`.
  - `graph` already builds a list of `(start, end, zoom)` pieces; adding speed and hold to each piece is the core of
    the change.
  - A fast part mutes or ducks the game's sound, and no part plays fast over a heard line.
  - Gag and dialogue keep rules 1-8 untouched.
  - Candidates are already in the Dec 6 `scout.md` under "NPC events":
    - the Caleb manure event in _152306;
    - the "trained to kill" road rage in _230327;
    - the bikini fight in _145657, 05:36-06:18.
- **Risk:**
  - It goes against the owner's own teardown, so the owner decides first.
  - Safety over a long window: blood in the first 7 s, swearing (censored captions), and the never-shown list over
    every part.
  - Locks must cover every part's seconds.
- **Test:**
  - memetest:
    - new checks for the event kind;
    - every old check unchanged and still passing;
    - a fast part never covers a heard line;
    - the parts lock exactly their seconds.
  - One render of an event, judged by the owner.
- **Size:** L.

### g. A cheap footage scout tool: transcript first, then contact sheets, notes saved per clip

- **Where:**
  - `day_scan.py`:
    - `transcribe_cmd` (Whisper on whole recordings, with the voice detector and beam 1, censored, to
      `transcripts\<stem>.json`);
    - `overview_cmd` (a frame every 10 s, 30 to a sheet);
    - `strip_cmd` (frames from a to b);
    - `page_cmd`.
  - The Dec 6 scout in `C:\AI\gta\review\2026-12-06`:
    - `extract_and_transcribe.py`;
    - `make_sheets.ps1` (sheets of 20 frames at 1 fps, 4x5 tiles of 480x270, with the 9:16 centre crop drawn in
      cyan);
    - `scout.md` (per clip: tests, NPC events, other moments, skip).
- **What Dec 6 shows:**
  - The format of `scout.md` worked. The five tests in Part 1 are four of its "Best 5 tests"; the fifth, the tow-winch
    van, came from its "Other moments".
  - It sent the model 3,647 single frames at 1 fps (`gemini-shots`, 64 MB) and made 188 sheets (74 MB) for about 61
    minutes of footage.
  - Its times are 1 fps guesses. The Scooter Bros times were off until frames were checked (memory:
    scooter-bros-short-dec1).
  - Its words are guesses too. It says the car came down "on white van & red car"; the frames show a white limousine
    and a red SUV.
- **Smallest change:** a `day_scan.py scout STEM ...` command that runs, in this order:
  1. `transcribe` if it hasn't run.
  2. A 1 fps sheet for each 20 s around the transcript's lines and clip.py's spikes, with the 9:16 crop drawn (as
     `make_sheets.ps1` did; `day_scan`'s sheets don't draw it). The 10 s overview covers the rest.
  3. `scout\<stem>.md`, a notes file for that recording in the Dec 6 format with its seconds filled in, which the
     reader (Claude in a session, or Gemini) completes. A later session reads the notes instead of watching again.

  Sheets only, never single frames. A recording whose notes exist is skipped.
- **Risk:**
  - The first transcript decides where the 1 s sheets go. A silent payoff (a crash with no lines) is found only by the
    spikes and the overview.
  - Sheet times are 1 s apart. Every time used in a script is still checked at 0.05 s with `strip_cmd`.
  - Whisper and ffmpeg are heavy jobs, so heavy.py's lock applies to each step.
  - It writes only to the day's review folder, never to the bank, the index or the records.
- **Test:**
  - A new suite, or indextest checks, on a short made-up video:
    - the sheets fall where the lines are;
    - the crop lines sit at the right x;
    - existing notes are never written over;
    - nothing outside the review folder changes.
- **Size:** S-M.

## Top 3, ranked by likely effect on how long viewers stay against effort

This ranking is judgement: the repo holds no audience-retention data for these changes. What there is:

- The Nov 22 Studio data: hits kept 71-74 % of viewers, flops 41-48 %, and the swipe is decided in the first 2-3 s
  (memory: first-seconds-rules).
- The view counts in `docs/meme-shorts.md` and the two reference Shorts above.

1. **(a) The title banner, 0-8 s, up to 5 words (M).** It works in the first 2-3 s, where the swipe is decided. It
   names the series ("Part 1", "Part 2") the way AmarOnly's Part 7 does, and it was the first problem Part 1 hit.
2. **(e) Slow-mo or a short hold on the payoff (M).** It fixes Part 1's 0.2 s second car without showing the swearing
   subtitle, and it gives each item's payoff time to land when our items are half AmarOnly's length.
3. **(c) A hit on each item switch, and louder music (S).** It is the cheapest: the music level is a script setting,
   and the hit is a small change in `plan_sfx`. It adds energy to all 38 s, not one moment.

**As PRs after Dec 15:**

- **PR 1, "Top banner and item-switch hits" (M):** (a) and the code part of (c). Before it, two `--review` renders at
  `music_volume` 1.6 and 2.0 (no code). Tests: `--only explainertest shorttest`, `--quick --frozen`, and `--full`
  once.
- **PR 2, "Show the payoff" (M, or L with d):** (e), with (d)'s `region` card if there is room. That fixes three of
  Part 1's four problems (the star, the counter, the 0.2 s car); the fourth, the ATM crop, is the scout's job. Tests:
  the same, plus banktest for the locks.
- **Next, not in the top 3:**
  - (g), the scout command (S-M). It saves footage-finding time and catches crop problems such as the ATM's before a
    script is written.
  - (b), mid-screen word captions (S). Try `"caption_style": "word"` in a `--review` render first; that needs no code.
  - (f), a long "event" meme kind (L). The owner decides first, because it goes against the owner's Nov 27 rules.

## Open questions for the owner

- (a) The banner text for a series: the title's words ("5 THINGS I TESTED") or "PART 2"?
- (c) Which `music_volume` by ear (1.0, 1.6, 2.0)? Are new tracks (hip-hop) wanted, and from where (licence)?
- (f) Should meme mode get a third, long "event" kind, against the Nov 27 rules for gags and dialogue?
- (g) "One image per 20 s" is read here as one sheet of 20 frames (1 fps) for each 20 s of footage, as on Dec 6. One
  frame every 20 s would be even cheaper but would miss most payoffs.
- (g) The Dec 6 scout's quota problem is not written down in its folder. This plan assumes it came from sending
  single frames (3,647) rather than sheets (188). That is unconfirmed.
