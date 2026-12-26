# One Short, from recording to upload

This is the real path of [What Happens If You FILM Cops In GTA 6?](https://www.youtube.com/shorts/CTAUYr0P3NM). It was posted on Dec 22, 2026, and
71.3% of viewers stayed to watch. It is a good example because three things went wrong on the way, and each one was caught before it was posted.

| Step | What happened | Who did it |
|---|---|---|
| 1. Record | I drove into a car park on Dec 8 and filmed a police stop with the in-game phone. The recording went into the library with the others | me |
| 2. Find | On Dec 22 AI agents looked through my old footage and made five new drafts. This was one of them | Gemini, Claude Code |
| 3. Choose | I picked this draft for the day and wrote its new script around the game's own dialogue | me |
| 4. Confirm | The script rests on one fact, `own-film-the-cops`. I confirmed it against the recording | me |
| 5. Render | 13 shots, 22.1 seconds. The render took 13.6 seconds | code, Kokoro |
| 6. Check | READY, with 12 flags for me to look at or listen to | code, Qwen3-VL, Whisper |
| 7. Post | I watched it, uploaded it, and its footage was locked | me |

## What went wrong

**1. A quote had the wrong speaker.** The first draft of the fact gave the line about tagging the officer to the man being arrested. The game's
subtitle says "Lucia", the player's own character. Every quote was read again frame by frame, and the fact went back to *unverified*. While it is
unverified, no script can use it, so the draft could not be posted by mistake.

**2. The safety labels were wrong about the scene.** The scene is filmed through the in-game phone, so the usual minimap is not there. The
pipeline takes a missing minimap as a sign of a cutscene, and a phone on the screen is blocked too. I approved those exact seconds, with my reason written in the script:

```json
{
  "from_s": "0:17.5",
  "to_s": "1:01.6",
  "why": "My own phone camera filming the cops in free roam. No menu, no story spoilers."
}
```

The approval covers only those 44 seconds, and only those two labels. The locks, the blood check and the swearing check still ran there.

**3. Hiding the subtitles looked bad.** The first version blurred the bottom of the picture to hide the game's subtitles, and a hard block covered a
quarter of almost every shot. The fix was a closer frame that leaves the subtitles outside the picture. A blurred band is now one of the four things that
stop a render.

## What the checks said at the end

| Check | Result | Limit |
|---|---|---|
| Length | 22.1 s | 18 to 60 s |
| Picture changes | 5.4 in 10 s | 4 to 6 |
| Longest time with no change | 2.9 s | 3 s |
| Loudness | -14.1 LUFS | |
| True peak | -1.4 dBTP | under -1 |
| Spoken words | 35 by the voice, 44 by the game | 55 to 200 together |
| Verdict | **READY** | |

Whisper also shows why I still listen myself. It heard the officer's "'Ey, yo... camera over here" as "Hey, you'll camera over here". So every shot that
plays the game's own sound carries a flag that says: listen to it.

## What I took from it

- The AI found a good moment in old footage. It also got a speaker wrong. Finding ideas and stating facts need different levels of trust.
- A false alarm from a safety label is fine, if there is a narrow way to overrule it that leaves a written reason.
- The script is in [`examples/series/2026-12-22-film-the-cops.json`](../examples/series/2026-12-22-film-the-cops.json), and the notes of that day are in
  [`build-day-2026-12-22.md`](build-day-2026-12-22.md).
