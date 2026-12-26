# What I measured, and what I decided

An AI feature can look good in a demo and still add nothing. So the main questions about this pipeline got a small test, and the answer decided what stayed.
The samples are small, and each section says how small.

| Question | Answer | Decision |
|---|---|---|
| [1. Does a vision model pick better clips?](#1-does-a-vision-model-pick-better-clips) | No gain on new footage | Off by default |
| [2. Can pixel rules count wanted stars?](#2-can-pixel-rules-count-wanted-stars) | Yes, after one fix | Code counts the stars |
| [3. Do keyword rules understand a sentence?](#3-do-keyword-rules-understand-a-sentence) | The first version did not | Rewritten, and two looks must agree |
| [4. Can a small model check a big model's notes?](#4-can-a-small-model-check-a-big-models-notes) | Partly. Too many false alarms | It warns, it never removes |
| [5. What keeps viewers watching?](#5-what-keeps-viewers-watching) | A steady first shot goes with it | The pipeline warns about early cuts |

## 1. Does a vision model pick better clips?

**The idea (October, GTA 5).** `clip.py` picks loud and busy moments. A local vision model then looks at each one and rejects the boring ones.

**The test.** I compared seven settings on two development videos. Before I opened two new videos, I wrote down the rule for choosing the final setting and froze the
code, the prompts and the model versions. I rated every new clip before seeing any model's answer. Then each setting ran once.

| Postable clips in the top 5 of each video | Development (2 videos) | New footage (2 videos) |
|---|---:|---:|
| No vision model | 8 of 10 | 5 of 10 |
| The chosen setting (4B model + star rule) | 8 of 10 | 5 of 10 |
| The worst setting (4B model told about the stars) | 8 of 10 | 4 of 10 |

**The answer.** The chosen setting made exactly the same clips as no model at all, and used 69.4 seconds of model time. As a judge, it agreed with me on all 12 rated
development clips, and on only 8 of the 14 new ones.

**What I did.** The model is off by default. Those videos now count as development data, so a new claim needs new footage.

**How sure am I?** 14 rated clips from 2 videos is weak evidence, and one of the videos had only 4 candidates, so no setting could change its clips. It is enough to say "no gain seen", and not enough to say "never useful".

Full record: [the plan](../eval/HELDOUT_PLAN.md), [the results](../eval/BASELINE.md#v8-the-one-time-held-out-test-2026-10-24),
[every prompt version and why it changed](../prompts/LOG.md).

## 2. Can pixel rules count wanted stars?

GTA 6 shows a red camera icon during a robbery, in the same place as the last wanted star. The reader counted it as a star.

| 27 real frames, counted by eye | Before the fix | After |
|---|---:|---:|
| Frames with the right count | 19 | 27 |
| Camera icon read as a star | 8 of 12 | 0 of 12 |

**How sure am I?** I set the rule using these same frames, so 27 of 27 is expected. The useful part is the size of the old error, and the wide gap around the new
limit: the icon measures 0.49 to 0.53, a real star 0.00 to 0.15, and the limit is 0.30.

## 3. Do keyword rules understand a sentence?

`payoffs.py` reads the vision model's own words to find an animal attack or a stolen aircraft. The first version was perfect on the sentences it was written with. Then a
reviewer wrote 30 sentences to break the attack rule, such as "nearly attacked" and a shark on a billboard.

| Attack rule, on the reviewer's 30 sentences | First version | Now |
|---|---:|---:|
| Precision (how many of its hits are right) | 29% | 100% |
| Recall (how many real attacks it finds) | 50% | 100% |

**How sure am I?** The new version was fixed until these sentences passed, so its 100% is a regression check. The lesson is the first column: a rule tested only on its own
examples looks perfect. That is also why a payoff counts only when two separate looks agree.

You can run this one without any footage: `python eval/gta6_mini_eval.py --part b`. More in [GTA6_MINI_EVAL.md](../eval/GTA6_MINI_EVAL.md).

## 4. Can a small model check a big model's notes?

Gemini watches a clip and writes a note. A small local model then describes 3 frames of the big moment without seeing the note, and the two are compared.

The prompts, the rule and the wrong pairs were committed before the test, and it ran once.

| | Result | My target |
|---|---:|---:|
| Wrong notes caught (20 notes paired with the wrong clip) | 18 | 16 or more |
| Good notes flagged by mistake (of 48) | 8 | 6 or fewer |
| The one note that really was wrong | caught | caught |

**What I did.** It missed one target, so it may only add a warning. The page says "not reliable yet" by itself, and it goes on saying so until a new version is measured.

Full record: [watch.md](watch.md), [`watch_check_proof.json`](../prompts/watch_check_proof.json).

## 5. What keeps viewers watching?

This one uses real viewers. "Stayed to watch" in YouTube Studio is the share of people who did not swipe away.

- In December I tried showing the ending in the first two seconds. Those Shorts kept 51 to 60% of viewers.
- The three best Shorts kept 71 to 83%. Each opens on one steady shot of about three seconds while the voice asks its question.

**What I did.** The early ending is now optional, and the pipeline warns when the first cut comes before 3 seconds.

**How sure am I?** Not very. These are 10 different Shorts and nobody controlled what else changed. I treat it as a strong hint.

Full record: [series.md](series.md), section 8, and [build-day-2026-12-19.md](build-day-2026-12-19.md).

## What is still missing

- A held-out test on GTA 6 footage, planned before the footage is opened.
- Star frames at night, and with three or more stars.
- A test of the full agent run over several weeks: how many of its ideas I would really post.
