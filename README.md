# gta-clipper

[![tests](https://github.com/UditBuilds/gta-clipper/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/UditBuilds/gta-clipper/actions/workflows/tests.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

<img src="docs/images/film-the-cops.gif" align="right" width="200" alt="Eight seconds of a finished Short: a question over one steady shot, then the game's own dialogue with captions">

**An AI pipeline that turns my raw PS5 recordings of GTA 6 into fact-checked YouTube Shorts.**

I play the game and record it. Local AI models watch the footage and label it. An agent suggests ideas. Code cuts, voices and
captions the video, then tries to find a reason to stop it. I watch what is left and decide: post, fix or skip.

- **Real output:** 35 Shorts are public on [Proof in Vice](https://www.youtube.com/@ProofinVice), with more than 100,000 views
  together.
- **Mostly local:** vision, speech and voice models run on one laptop. Gemini and Claude do the two jobs that need a bigger model.
- **Tested:** 1,034 automated checks run on GitHub for every pull request.
- **Measured:** the main AI feature of version 1 failed its own test, so it is switched off.

*Numbers are from Dec 25 and 26, 2026. The clip on the right is
[a real Short](https://www.youtube.com/shorts/CTAUYr0P3NM), shortened.*

<br clear="right">

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/pipeline-dark.svg">
  <img src="docs/images/pipeline-light.svg" alt="Map of the pipeline in three rows: find moments, make a Short, check it. Colours show whether code, a local model, a cloud model or I do each step.">
</picture>

The colours are the main idea. Models describe what they see. Code decides what is allowed. I confirm facts and press upload.

There are two kinds of Short. An **info Short** has a script and an AI voice, and is shown above. A **meme Short** starts from a funny
moment I saved while playing, and keeps the game's own sound.

| Job | Model | Where it runs |
|---|---|---|
| Label footage, check safety | Qwen3-VL 4B through Ollama | laptop |
| Hear speech and swearing | faster-whisper `small.en` | laptop, CPU |
| Read the script aloud | Kokoro | laptop |
| Watch clips and rank ideas | Gemini, as an agent | cloud |
| Draft scripts | Claude | cloud |

More maps: **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**. One real example from start to end:
**[docs/ONE_SHORT.md](docs/ONE_SHORT.md)**.

## The engineering, in six points

**1. A test plan written before the test, and a result I did not want.** Version 1 used a vision model to reject boring clips. I wrote
the rules and froze the code before opening the test videos, and rated every clip before seeing a model's answer. The model changed
nothing on the new footage and cost 69 seconds of model time. It has been off by default since. ([docs/EVALUATION.md](docs/EVALUATION.md))

**2. Claims are checked by code.** Every script line lists the facts it uses. A line with an unverified fact, or a number that no fact
backs, stops the build. Facts about my own footage are confirmed by me, never by an AI. ([facts.py](facts.py), [facts.json](facts.json))

**3. An agent on a short leash.** Gemini gets one folder with the clips and a brief. After each call, code reads the agent's own trace. If it ran a
command, opened a browser, started a sub-agent or touched a file outside the folder, all its notes are thrown away.
([watch.py](watch.py), `judge_trace`)

**4. The checker is measured too.** A local model checks the agent's notes against the picture. It caught 18 of 20 wrong notes, but also
flagged 8 of 48 good ones, and my limit was 6. So it may warn, and it may not remove an idea.
([docs/watch.md](docs/watch.md))

**5. It fails closed.** A new video is marked NOT READY first. Only passing every check removes the mark. If the safety model is not running,
the answer is NOT READY, not "probably fine". ([make_short.py](make_short.py))

**6. Mistakes become guards.** On Dec 15 a broken test changed my real footage library. The next day the repo got a guard that blocks
any test from writing to my real folders, and one blocked write fails the whole run. ([docs/test-guard.md](docs/test-guard.md))

## Results

| Short | Views | Stayed to watch |
|---|---:|---:|
| [Can you SURVIVE this GTA 6 overpass jump?](https://www.youtube.com/shorts/WVUVaY13tJo) | 20K | 63.0% |
| [5 Things I TESTED in GTA 6 Part 1](https://www.youtube.com/shorts/IqXZd5z30pY) | 9.4K | 83.1% |
| [What Happens If You FILM Cops In GTA 6?](https://www.youtube.com/shorts/CTAUYr0P3NM) | 6.7K | 71.3% |
| [This Car Was LOCKED In A Container In GTA 6](https://www.youtube.com/shorts/aTazV40Ii9Q) | 3K | 61.6% |

"Stayed to watch" is the share of people who did not swipe away (YouTube Studio). These are four of the better ones. The weakest recent Short
kept 26.5%. The best ones open with a question over one steady shot, so the pipeline now warns when the first cut comes before 3 seconds.

## What failed, and what I changed

| What I tried | What happened | What I did |
|---|---|---|
| A vision model that rejects boring clips (Oct) | No gain on new footage | Switched it off, kept the test |
| Fully automatic Shorts, no human (Nov) | 1 video instead of 3 on launch night, then flat views. The AI picked "funny" moments for their swear words | Froze it. I now mark moments and confirm facts |
| Showing the ending in the first 2 seconds (Dec) | Kept 51 to 60% of viewers. Steady openings kept 71 to 83% | Made it optional, off by default |

## Honest limits

- The evidence is small. The held-out test has 14 rated clips from 2 GTA 5 videos, and there is no held-out GTA 6 test yet.
- The view numbers are not a controlled experiment. Some early Shorts were cut partly by hand while I was building this.
- The AI cannot tell what is funny. I can, so I still choose.
- It is built for one Windows laptop, with fixed paths such as `C:\AI\gta`. My recordings are not in the repo.
- The programs sit in one flat folder. [The file map](docs/ARCHITECTURE.md#4-which-file-does-what) shows what each one is for.

## Try it

You do not need my footage or a GPU for this one. It replays about 80 test sentences against the first and the current version of a text rule,
and shows where the first version was wrong. It needs Git and Python 3.13 or newer.

```
git clone https://github.com/UditBuilds/gta-clipper
cd gta-clipper
python eval/gta6_mini_eval.py --part b
```

Setup for the full pipeline, the tests and the daily commands: **[docs/RUNNING.md](docs/RUNNING.md)**.

## Read more

| Page | What is in it |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | The design maps: steps, gates, the agent call, footage states, files |
| [ONE_SHORT.md](docs/ONE_SHORT.md) | One real Short, from recording to upload, with its mistakes |
| [EVALUATION.md](docs/EVALUATION.md) | What I measured, how, and what I decided |
| [RUNNING.md](docs/RUNNING.md) | Setup and commands |
| [All docs](docs/README.md) | Guides, evaluation records and the build diary |

## How I built it

I am a solo builder and I work with AI agents. Claude Code writes the code from my briefs, and Gemini reviews pull requests read-only.
I set the goals, design the tests, rate the clips, confirm the facts, decide what to keep and merge every change. 81 pull requests are merged
since Oct 20, 2026, and [the engineering log](docs/ENGINEERING_LOG.md) has the early ones in order.

## Licence

The code is [MIT](LICENSE). The two fonts have their own open licences in [`fonts/`](fonts). This is a fan project with no connection to
Rockstar Games or Take-Two. Grand Theft Auto belongs to them, and the clip above is my own gameplay.
