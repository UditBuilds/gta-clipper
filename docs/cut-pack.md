# Cut packs: check a Short's words against the footage in one go (Dec 15, 2026)

Before every Short, each line of its script is checked against the frames. Until Dec 15 that was done by hand, a burst of
frames at a time (15-40 minutes). `cut_pack.py` puts everything needed into one folder, in well under a minute a cut.

```powershell
.\.venv-tts\Scripts\python.exe cut_pack.py "Grand Theft Auto VI_20261212151310" 83.5 97.0 --note "Part 3: cop bump"
.\.venv-tts\Scripts\python.exe cut_pack.py --script script.json        # a pack for every shot, and lines.md
```

- The name is a recording in `C:\AI\gta\input` or a saved clip in `C:\AI\gta\marked`, without `.webm`.
- The two times are seconds of that file: `83.5`, or `1:23.5`.
- `--focus 0.42` draws the crop where a script's `"focus": 0.42` puts it. Without it the crop is in the middle.
- The folder is `C:\AI\gta\review\<today>\cut-pack\<name>_<from>-<to>\`, or the one `--out` names.
  With `--script` it is `cut-pack\<the script's name>\`, with a folder in it for each shot.

## What each file is for

- **pack.md**: start here. The file and what it is, the conflicts in one line each, the list of files, an empty checklist.
- **sheet.jpg**: a frame every 0.5 s. What happens, and when. Only what is between the yellow lines is in the Short.
- **edges.jpg**: 10 frames a second of the first and of the last second. Does the cut start and end on the right frame?
- **hud.jpg**: the minimap, the stars and the subtitles, zoomed 2x, one row a second. Star counts, money, clock, subtitles.
- **words.txt**: what is said, with times. Swear words are marked. Whisper mishears names and shouting.
- **labels.txt**: what the index says is there, and every lock, rejected span and never-shown moment.

A span over 60 s has more sheets (`sheet_2.jpg`), and hud.jpg has five rows a page (`hud_2.jpg` and on).

## How Gemini (or anyone) uses a pack

1. Open pack.md and read the conflicts. A `LOCKED`, `REJECTED`, `NEVER SHOWN` or `NEVER USE` line means the cut can't be
   used as it is.
2. Take each script line in turn. Find the seconds it is about on sheet.jpg, by the stamps.
3. Check it: what happens on sheet.jpg, the exact cut on edges.jpg, a star count or money on hud.jpg, a quote on words.txt
   and the subtitles on hud.jpg.
4. Is the thing the line names between the yellow lines? If not, the viewer won't see it.
5. Fill in one row of the checklist a line: `line - seconds - what the frames show - OK / over-claim / unsure`. Write what
   the frames show, not what the line says. Over-claim: the frames don't show it, or show less. Not sure is "unsure".

With `--script`, read `lines.md`: each line's words, its shots and their packs, and a checklist row for each line.

## What to know

- The stamp on a frame comes from that frame's own time in the file. It is cut to the tenth, not rounded.
- A frame is the first one at or after its half second (or tenth), so at most one frame late.
- The labels come from the vision model and the HUD reader. They are hints: a star that blinks can be missing from them.
- The HUD areas come from the HUD profile the file's index was made with. With a no-HUD profile, or no index, pack.md says
  so and the four corners are shown instead. No profile says where the money or the ammo is; GTA 6 shows both at the top
  right, which is in the zoom.
- A saved clip cut from a recording gets that recording's labels, moved to the clip's seconds (up to 0.5 s off).
- Locks are matched by gameplay time (saved_clips.lock_view), whichever file they were written under.
- `--script` makes the voice to time the shots exactly (nothing is rendered), and packs what would be on screen: the opening
  payoff flash and the closing shot the tool adds too. Pictures and text cards get no pack.
- It only reads. It writes the pack folder and nothing else, refuses a folder of the owner's data or the repo, and takes
  heavy.py's lock (ffmpeg and Whisper), so it can't run during a render or a bank build.

Checks: `cutpacktest.py`.
