# Architecture: the design maps

Seven short maps of how gta-clipper is built. Each one answers one question.

1. [What are the big parts?](#1-what-are-the-big-parts)
2. [How does a Short get stopped?](#2-how-does-a-short-get-stopped)
3. [How is the agent kept under control?](#3-how-is-the-agent-kept-under-control)
4. [Which file does what?](#4-which-file-does-what)
5. [What happens to a piece of footage?](#5-what-happens-to-a-piece-of-footage)
6. [Where does the data live?](#6-where-does-the-data-live)
7. [How do the tests run?](#7-how-do-the-tests-run)

At the end: [the design rules](#the-design-rules) behind all of it.

## 1. What are the big parts?

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/pipeline-dark.svg">
  <img src="images/pipeline-light.svg" alt="Map of the pipeline in three rows: find moments, make a Short, check it. Colours show whether code, a local model, a cloud model or I do each step.">
</picture>

- **Find.** Three looks at the same footage. Pixel rules read the wanted stars and the minimap. A vision model logs what happens every
  6 seconds. A second question to the same model looks for blood, menus, phones and cutscenes.
  Every usable moment then gets a label and a status in the content bank, so footage is not forgotten and not used twice.
- **Make.** An agent watches the best unused clips and ranks ideas. "No good idea today" is a valid answer. The idea becomes a script, and I confirm
  each fact before a voice reads it.
- **Check.** The gates in map 2. Then I watch it. Nothing uploads itself.

A **meme Short** (`meme_short.py`) skips the script. It starts from a moment I saved while playing, finds the biggest jump in sound and picture,
cuts around it and keeps the game's own sound. Then it meets most of the same gates.

## 2. How does a Short get stopped?

This is the path of an info Short through `make_short.py`. The Short is marked NOT READY as soon as the render starts, and only a full pass removes the mark.

```mermaid
flowchart LR
    s["script.json"] --> before["<b>Before the render</b><br/>facts and numbers<br/>title and length"]
    before -- problem --> halt["Stops here<br/>nothing is rendered"]
    before -- ok --> r["Render<br/>marked NOT READY"]
    r --> after["<b>After the render</b><br/>pacing and sound<br/>footage rules<br/>safety model<br/>Whisper<br/>picture checks"]
    after -- all pass --> ok["READY<br/>I watch it"]
    after -- any problem --> no["NOT READY<br/>with the reasons"]
```

| Gate | What it stops | Who checks |
|---|---|---|
| Facts and numbers | A line with an unverified fact, or a number that no fact backs | code |
| Title and length | A title over 46 characters, a script that is too short or too long | code |
| Pacing | Fewer than 4 or more than 6 picture changes in 10 s, or nothing new for 3 s | code |
| Sound | A true peak over -1 dBTP (it is limited, then measured again) | code |
| Footage rules | Footage that is already posted or rejected, and cutscenes, menus, loading screens | code, from the model's labels |
| Never shown | A child together with guns, a body or blood. A body together with blood | code, from the model's notes |
| Safety model | Blood in the first 7 s, a phone or a full-screen map | Qwen3-VL |
| Speech | Swearing in the first 7 s | Whisper |
| Picture | A blurred band, black bars, the "wasted" screen, a dark first picture | code |


- The checks after the render all run, so one report lists every problem at once.
- A Short that is NOT READY cannot be recorded as posted by accident: `bank.py posted` refuses its folder.
- If the safety model cannot run, the Short is NOT READY. An unchecked Short never counts as a safe one.
- A label can be wrong. I can approve exact seconds of a file, with my reason written in the script. Menus, locks and the safety rules still apply
  there. [ONE_SHORT.md](ONE_SHORT.md) shows a real case.

## 3. How is the agent kept under control?

`watch.py` starts Gemini through the Antigravity command line (`agy`). The agent is useful because it can watch video with sound. It is also the part I
trust least, so its work is checked from the outside.

```mermaid
sequenceDiagram
    autonumber
    participant W as watch.py (code)
    participant G as Gemini agent (cloud)
    participant Q as Qwen3-VL (local)
    participant U as Me
    W->>W: Choose clips. Skip posted, rejected and already watched seconds
    W->>W: Is enough quota left? If not, stop here
    W->>G: One folder: the clips and a brief
    G->>G: Watch a clip, save its note, open the next
    G-->>W: Notes, a ranking and a trace of every step
    W->>W: Read the trace. A command, browser, sub-agent or outside file means every note is refused
    W->>Q: Here are 3 frames of the payoff. What do you see?
    Q-->>W: A description, made without seeing the note
    W->>W: Do the note and the picture fit? If not, add a warning badge
    W->>U: ideas.html, at most 5 ideas
    U->>U: Pick one, or none
```

Three details that matter:

- **The trace is the evidence.** The agent is told the rules in its prompt, but the code never assumes it followed them.
- **A stopped run continues.** Every watched second is recorded, so no clip is paid for twice.
- **The frame check can only warn.** It was measured and missed its target ([EVALUATION.md](EVALUATION.md#4-can-a-small-model-check-a-big-models-notes)).

## 4. Which file does what?

The programs are in one flat folder. They fall into five groups.

```mermaid
flowchart TB
    subgraph run["Commands I run"]
        r1["import_ps5 · bank · watch<br/>day_scan · make_short<br/>meme_short · cut_pack"]
    end
    subgraph und["Understand"]
        u1["clip · index · vlm · speech<br/>scout · payoffs<br/>saved_clips · series_tags"]
    end
    subgraph make["Make"]
        m1["explainer · series<br/>preview · picker<br/>tag_media · subtitle_crop"]
    end
    subgraph gate["Gates"]
        g1["facts · truth · safety<br/>stops · footage_short<br/>repeats · checkpack"]
    end
    subgraph base["Shared base"]
        b1["library · heavy · fastff<br/>backup · testguard"]
    end
    run --> und & make & gate
    und & make & gate --> base
```

**Commands I run**

| File | Job |
|---|---|
| `import_ps5.py` | Copies new files from the USB stick and sorts them into recordings, saved clips and "unsure" |
| `bank.py` | Builds the content bank, and locks footage after I post (`posted`) or refuse it (`rejected`) |
| `watch.py` | Lets the Gemini agent watch clips and writes a ranked list of ideas |
| `day_scan.py`, `scout.py` | Turns a day of footage into pages of frames, words and labels that are quick to read |
| `make_short.py` | Makes an info Short from a script. `--check` renders nothing, `--preview` makes a draft that cannot be posted |
| `meme_short.py`, `meme_marked.py` | Makes a meme Short from each moment I saved |
| `cut_pack.py` | Puts the frames, words and labels of one cut in a folder, to check a line against the footage |
| `backup.py` | Copies my records to cloud storage every night and keeps 14 copies |

**Understand**

| File | Job |
|---|---|
| `clip.py` | Reads the HUD from pixels and scores loudness and movement. On its own it is the October GTA 5 clipper |
| `index.py`, `vlm.py` | Asks the vision model what happens, every 6 seconds |
| `speech.py` | Whisper: what is said, and where the swearing is |
| `payoffs.py` | Counts an animal attack or a stolen aircraft only when two separate looks agree |
| `saved_clips.py` | Works out which recording a saved clip was cut from, so locks follow the gameplay and not the file name |
| `star_check.py` | A page to check the star counts by eye |
| `series_tags.py` | Says which series each moment could fit, and why |
| `calibrate.py`, `calibrate_guided.py` | Makes a HUD profile for a new game or screen layout |

**Make**

| File | Job |
|---|---|
| `explainer.py` | The renderer: voice, word captions, music, sound effects, ffmpeg |
| `series.py`, `series.json` | The settings that each series of Shorts starts from |
| `preview.py` | What a draft pretends is approved, and the list of what I must really approve |
| `picker.py`, `tag_media.py` | Finds one of Rockstar's published pictures by what it shows |
| `subtitle_crop.py` | Checks whether a crop cuts through the game's own subtitles |

**Gates**

| File | Job |
|---|---|
| `facts.py`, `facts.json` | The facts a Short may state, and the check that it states nothing else |
| `safety.py` | The safety question, the things that are never shown, and the loudness limit |
| `stops.py` | Blur, black bars, the "wasted" screen and a dark first picture |
| `footage_short.py` | The footage locks. Its old command is retired |
| `repeats.py` | Warns when a script repeats an earlier Short |
| `watch_proof.py` | Measures how good the check of the agent's notes is |
| `checkpack.py` | A folder for a second checker who has not seen how the Short was made |
| `truth.py` | The rules for on-screen claims in the frozen automatic mode, and the shared hook rules |

**Shared base**

| File | Job |
|---|---|
| `library.py` | Searches the footage index |
| `heavy.py` | Lets one heavy job run at a time, and guards the records while they are written |
| `fastff.py` | Picks the ffmpeg that starts faster |
| `testguard.py` | Stops tests from changing real folders |
| `run_tests.py`, `testkit.py`, `*test.py` | The test runner, its helpers and the 31 test suites |
| `hooks.py` | Small text helpers for captions |

**Other folders**

| Folder | What is in it |
|---|---|
| `prompts/` | Every prompt version, with a log of why each one changed |
| `eval/` | Answer keys, blind ratings, scoring scripts and results |
| `examples/` | The scripts of real Shorts and drafts |
| `profiles/` | HUD layouts for GTA 5 and GTA 6 |
| `docs/` | These pages, guides and the build diary |
| `archive/` | Old code that no longer runs, kept with the reason |

`launch.py`, `assemble.py`, `cutplan.py`, `steady.py` and `proof.py` belong to `/launch`, the fully automatic mode. It is frozen: tested, but no longer used.
Some of their functions are still shared with the live programs.

## 5. What happens to a piece of footage?

```mermaid
stateDiagram-v2
    direction LR
    [*] --> new: indexed
    new --> rendered: a Short is made
    rendered --> posted: I uploaded it
    new --> rejected: I said no
    posted --> [*]: locked
    rejected --> [*]: locked
```

Only my own decision locks footage. A render does not, because most renders are drafts. Locks are stored as gameplay time, so the same moment stays locked even
in a second file with another name.

## 6. Where does the data live?

The code is public. The recordings and my records stay on the laptop, outside the repo.

| What | Where | Note |
|---|---|---|
| Recordings and saved clips | `C:\AI\gta\input`, `C:\AI\gta\marked` | Programs only read them |
| Footage index | `C:\AI\gta\library` | One folder per recording |
| Content bank | `C:\AI\gta\bank` | One JSON file, and a page to browse it |
| Footage locks | `C:\AI\gta\shorts\_used_footage.json` | Written only under a lock |
| Finished Shorts | `C:\AI\gta\shorts` | Video, script, claims, safety report and log |
| Facts and posted topics | `facts.json`, `posted_topics.json` | In the repo, so every change has a history |

Records are written whole or not at all. If one is damaged, every program that needs it stops with an error instead of reading it as empty.

## 7. How do the tests run?

```mermaid
flowchart LR
    lap["<b>On my laptop</b><br/>the suites I touched<br/>then --quick<br/>then --full, once"] --> pr["Pull request"]
    pr --> ci["<b>GitHub</b><br/>1,034 checks<br/>on Windows"]
    ci --> rev["<b>Gemini</b><br/>read-only review<br/>of bigger changes"]
    rev --> merge(["I merge"])
```

- A check must return a real True or False. A suite that prints no result, or runs fewer checks than listed, fails the run.
- While tests run, nothing can write to my real folders ([test-guard.md](test-guard.md)).
- Gemini reviews the bigger changes. A review finding is a claim until a new check fails because of it. Then it gets fixed.

## The design rules

1. **Models describe, code decides.** A model never has the last word on what is allowed.
2. **Use pixels where pixels are reliable.** Wanted stars are counted from colour and shape. The vision model reported stars in clips that had none.
3. **When it matters, two looks must agree.** One answer from one model is not enough for a payoff.
4. **Fail closed.** "Could not check" means NOT READY.
5. **Only I confirm facts about my footage, approve seconds and post.** Previews can pretend an approval, but they can never be posted.
6. **One heavy job at a time.** The laptop has 24 GB of memory, and on launch night a job was stopped twice because memory ran low.
7. **Few dependencies.** Most programs use only Python's standard library and ffmpeg. The voice and speech tools have their own environment.
8. **Freeze or archive, with a reason.** Old modes stay readable, out of the way of the live code.
