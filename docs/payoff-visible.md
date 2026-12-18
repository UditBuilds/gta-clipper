# Payoffs people can see (Dec 17, Part B of the build day)

Part 3 (posted Dec 16) showed its payoffs in small cards. On a phone a 4:5 card of a 16:9 recording shows the wanted stars a few
pixels high: nobody sees the star that blinks. Three things make a payoff big, and one rule makes a series use them.

## 1. Deep lock-ons: `"zoom_max"` up to 3

```json
{"beat": "lockon", "file": "input/Grand Theft Auto VI_20261212151310.webm", "at": "1:07.3", "box": [1661, 14, 244, 59], "zoom_max": 3}
```

A lock-on zooms at most 1.6x (`LOCK_ZOOM_MAX`) and only inside the picture, so a region at the picture's edge can't reach the
middle of the screen: the stars are 22 px under the top of the frame, and no crop that stays inside the frame brings them below
YouTube's buttons. `"zoom_max"` (1.1-3) over 1.6 makes it a deep lock-on (videos only):

- the picture is laid on a blurred, darkened copy of itself (0.45 as bright), padded on every side, so the window may run past
  the picture's edge and **never shows black**;
- the region's middle ends where every lock-on's does (x 510, y 815, half the tag's room off it), and the camera zooms about that
  point: the largest zoom up to `zoom_max` that keeps the box, its outline and its tag inside the safe area (x 60-960, y 380-1540);
- `--check` prints `Lock-on, deep: ...` for each, and the render prints it again and keeps it in log.json (`lock.source_px`,
  `lock.px_per_source_px`): how many of the recording's pixels the screen shows at the end of the zoom, and how many screen pixels
  each one is. The recordings are 1920x1088 (1080p): past about 3 screen pixels a recording pixel the picture gets soft.

A lock-on without `zoom_max` is placed and drawn exactly as before.

## 2. Named HUD regions: `"hud": "stars"`

```json
{"beat": "lockon", "file": "input/Grand Theft Auto VI_20261212151310.webm", "at": "1:07.3", "hud": "stars"}
```

`hud_regions.json` names parts of GTA 6's HUD, the same names for both layouts (gta6, the small minimap, to Dec 4; gta6_bigmap
from Dec 5):

| region | box in the 1920x1080 frame | what it is |
|---|---|---|
| `stars` | 1661, 14, 244, 59 | the six star slots (the profiles' stars box, 1669, 22, 228, 43) and 8 px round them |
| `notification` | 1496, 944, 400, 108 | the box at the bottom right where the game says what you earned ("Strength Workout +11%"), measured on one frame (`_20261128123932` at 18:29.0) |

make_short.py turns the name into the box of the recording's own layout (its index's profile; with no index, by its date), in
the video's own pixels, and gives it `"zoom_max": 3` unless the beat says its own. A name the layout hasn't got, a `hud` with a
`box`, a `hud` on a shot that isn't a lock-on, and a recording indexed without its HUD (gta6_nohud) are problems. The key is
`hud`, not `region`: a shot's `"region"` is the picker's (a Rockstar picture's place, `"region": "Vice City"`), and stays so.

**Why not in profiles\*.json:** the index keeps each recording's HUD samples with the SHA-256 of its profile's bytes
(`index.pass_fields_of`). One more key there and the next `bank.py build` would read every recording's HUD again.

## 3. `line_payoff_full` (series.json)

On for `tests` and `cars`: each line's last shot is its payoff, and must be full screen (`"beat": "full"`) or a lock-on. A line
that ends on a card (any `card`, `compare`, `snippet`, `count`, a text card or a framed picture) stops `--check`, naming the line.
Off for `mystery` and `npc`.

## 4. The proof: Part 3's cop line with the stars locked on

`examples/payoff-visible/part3-cop-stars.json` is Part 3 as posted, but the cop line ends on `"hud": "stars"` instead of the
4:5 card with a circle. Review render only: `C:\AI\gta\review\2026-12-17\proof-stars`. It came out READY because Part 3's
footage isn't locked: `_used_footage.json` has its folder as "rendered", not "posted" (`bank.py posted` hasn't been run for it,
Dec 17). Once it is, a re-render like this one is NOT READY for posted footage, as it should be.

**The render (Dec 17, 22:3x): READY as a review render, nothing recorded.** The cop line's last shot is a deep lock-on at
18.3-20.1 s of the Short:

- **zoom 1.96x** (of 3x allowed): the stars box is 244 px of the recording wide, and at 1.96x it fills the 900 px safe width
  (852 px on screen with its outline). So the zoom stopped at the box's width, not at 3x.
- **at its end the screen shows 303x538 px of the recording, each 3.57 screen px.** The star is a clear white star about 30 px
  across on a 1080x1920 screen (in Part 3's 4:5 card it was a few pixels).
- Above the picture's top edge the screen shows the dimmed, blurred copy: no black bars.
- The box holds all six star slots and only one star is lit, so most of the box is grass. A box round the one slot (or a
  `"stars_1"` part in hud_regions.json) would zoom to 3x: each recording pixel about 5.5 screen px, softer. The owner decides
  which looks better.

Frames: `C:\AI\gta\review\2026-12-17\proof-stars\short.mp4` at 18.3-20.1 s.

## Checks

seriestest.py, 6 new (failing on the code before Part B): `a_deep_lock_on_brings_a_region_at_the_edge_into_the_safe_area`,
`a_deep_lock_on_shows_its_region_big_in_the_middle_and_no_black`, `the_hud_regions_have_the_same_names_in_both_gta_6_layouts`,
`a_lock_on_names_a_hud_region_instead_of_pixels`, `line_payoff_full_stops_a_line_that_ends_on_a_card`,
`check_says_how_sharp_a_deep_lock_on_is`; and `check_prints_every_setting_and_where_it_came_from` expects the tenth setting.
