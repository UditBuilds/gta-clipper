# Factory plan: from footage to "post or skip" (Dec 22, 2026)

A plan only; nothing here is built. The goal: one command from new footage to a few previews, and one review a day for the owner. The numbers
are from today's test (`C:\AI\gta\review\2026-12-22\factory\runlog.md`).

## 1. The steps today

| Step | Script | By hand |
|---|---|---|
| Copy from the stick | `import_ps5.py` | the owner runs it; unsure clips wait in `import-unsure` |
| Index | `bank.py build --only` | choosing files; under 15 s is refused |
| Choose and cut 48 clips | `pool.py` (scratch) | the whole list |
| Gemini watches | `agy_batch.sh` (scratch) | every prompt, start and quota check |
| Check its notes against frames | none | all of it |
| Pick the Shorts | Gemini's top 10 | the choice, the search for repeats |
| Script, facts, framing | `cut_pack.py`, `make_short.py --check` | all the writing |
| Previews | `make_short.py` in `review_if_approved.py` (scratch) | the pretend approvals |
| Fresh checker, then Gemini as a stranger | `checkpack.sh` (scratch) | the brief, the fixes, the report |

"Scratch" means it is not in the repo. That is the first thing to fix.

## 2. Where the owner is needed

Today: moving unsure clips, confirming facts by ID, approving seconds, watching, uploading, `bank.py posted`.

**The change: one page a day.** Each preview shows the video, the title, each fact in plain words beside its frame, and the seconds to approve
with the reason. He answers **post**, **skip**, or "this fact is wrong".

- **post** confirms exactly the facts and seconds shown for that Short, then makes the real render.
- A wrong fact stops that Short. **skip** changes nothing: the footage stays free.
- Still his alone: the final look, the upload, and pasting the link, which locks the footage.

## 3. Gemini budget

| Measured today | 5-hour quota | Week |
|---|---|---|
| Watching 49 clips, 7 calls | 160 %: 3.3 % a clip | 41 %: 0.84 % a clip |
| A batch of 8 | 21-35 % | 5-9 % |
| Ranking all notes | 10 % | 2 % |
| Six finished Shorts as a stranger | 10 % | 2 % |

- **One 5-hour window:** about 24 clips. **One week:** about 120, or 85 with a ranking and a stranger check every day.
- **Plan 10 clips a day.** That uses about 87 % of a week. This week only about 4 a day: 54 % is left until Dec 29.
- **Which clips:** saved clips first, because he pressed save for a reason; then the bank's best new moments. Cut to 60 s, never a whole
  recording. Leave out locked, rejected, never-shown, mission, drafted and already watched footage.

## 4. Today's mistakes, and the check that would have caught each

| Mistake | The check |
|---|---|
| A hard blur block on film-the-cops; both checkers missed it | A blurred subtitle band stops the preview. The checker gets phone-size frames (720 px, not 270) and is asked "is any part blurred or black?" |
| Lucia's line given to the man at the car | Every quote keeps a picture of its subtitle; a second reader names the speaker from it |
| "I FILMED The Cops In GTA 6 And They Got MAD" | The checker names the second that proves the title and each line. A cause with no such second becomes "this, then this" |
| Gemini's no. 3 pick was a draft from Dec 18 | Compare its seconds and idea with every script in `examples`, the open PRs and `posted_topics.json` |
| Gemini described a chase that is in no clip | A reader who hasn't seen the note says what three frames show. If they disagree, watch again or drop it |

## 5. Build order: three small PRs

**PR 1, `watch`: footage to a ranked list.** Chooses, cuts, runs Gemini in batches, checks the notes. Useful alone: ideas every morning.
Its tests must prove:
- no locked, rejected or never-shown second gets in, and no recording is changed;
- no batch starts under 40 % of the 5-hour quota (one cost 35 %), and a stopped run goes on without watching a clip twice;
- a note that disagrees with its frames is not ranked.

**PR 2, `check`: a script to a checked preview.** Puts the preview render in the repo and adds section 4's checks, plus black bars and the red
"wasted" screen. Useful alone for every Short. Its tests must prove:
- each mistake in section 4, rebuilt in small, is caught, and a good script passes;
- a pretend approval never reaches a script, `facts.json` or a folder that can be posted.

**PR 3, `review`: the page and the answer.** Then one command runs all three. Its tests must prove:
- without "post", nothing is confirmed, approved or rendered for real;
- an answer for an older version of a script is refused;
- it never uploads, and never locks footage without a link.

Writing the script stays with Claude, between `watch` and `check`.

## 6. Unsure about

- **Can AI judge at all?** Gemini and the checker put the same Short last and second. Compare both with YouTube's numbers after 20 Shorts.
- **Is one "post" enough care for the facts?** It is easy to click through. He may want a tick for each fact.
- **The quota numbers are one day's**, and Google can change the limit.
- **Main story or side quest:** no tool here can tell. Only the owner knows.
- **Some days may give nothing.** 8 of 48 clips passed, so 10 a day may give 1 or 2 ideas.
