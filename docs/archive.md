# What was archived on Nov 29, 2026, and why

The repo had grown five render engines and a clipper mode that nothing live runs any more. This moves that code to
[archive/](../archive/README.md), unchanged, and retires only the checks that tested it. Nothing live changed behaviour:
the live paths below run the same code they ran before.

**Last commit where everything archived here ran: `505fd65`** (main after PR 43). Every archived file is a verbatim copy
from that commit. To bring anything back, check the original files out of it (`git checkout 505fd65 -- launch.py`); the
copies in archive/ use globals of the files they came from and don't run on their own.

## The live paths, and how "dead" was decided

Live: `meme_short.py marked` / `render`, `make_short.py`, `footage_short.py`, `bank.py`, `index.py` (with `clip.py`'s
HUD and audio scoring, `vlm.py`, `speech.py`), `day_scan.py`, and `/launch`'s render with engine v4 (`launch.py
render`, frozen but kept).

1. An import graph of all root modules (ast), and a reachability walk of `launch.py` and `hooks.py` from their live
   roots: `main()` with engine v4, and every `launch.X` / `hooks.X` that a live module uses. What only v1, v2 or v3
   reached is what moved.
2. After the cut: a pass for names the code uses but no longer defines (symtable): none in launch.py, clip.py, hooks.py
   or the changed suites.
3. Every live module imported under both Pythons (`.venv`, `.venv-tts`): 31 of 31 each. `--help` of launch, bank,
   meme_short, meme_marked, make_short, footage_short, index, clip, day_scan, explainer and run_tests: all start.
4. `run_tests.py --quick`, `--ci` and `--full`: every suite passes (the counts are below).

## What moved

| from | to | what |
|---|---|---|
| `launch.py` (726 lines) | `archive/launch_engines_v1_v3.py` | engine v1: `render_action`, `render_narrated` and their `tools`, `pick_music`, `mix_music`, `layout`, `narrated_script`, `check_peak` (the auto peak and cold open); engine v2: `render_story`, `story_script`, `story_spans`, `compare_of`, `line_anchors`, `anchor_rank`, `line_compare`; engine v3: `plan_v3`, `render_v3`, `v3_script`, `compose_plan`, `compose_beat`, `beat_key`, `beat_slots`, `place_insets`, `auto_beats`, `v3_spans`, `full_screen_share`, `explainer_error`; and the constants only they read (`END_PILL`, `NARRATED_LENGTH`, `GAME_LUFS`, `MUSIC_LUFS`, `MIX_LIMIT_DB`, `MUSIC_FADE_*`, `PEAK_SLACK_S`, `HOOK_SECONDS`, `STORY_LENGTH`, `ANCHOR_STOP`, `ENGINE_V3_BEATS`, `TOPIC_LENGTH`, `ACTION_V3_LENGTH`, `PAYOFF_V3`, `BEAT_NEAR_S`) |
| `hooks.py` (564 lines) | `archive/hooks_burner.py` | the whole file: hooks.txt, banners, cold opens, zooms, voiceovers. The live `hooks.py` is now 44 lines: `clean_hook`, `escape_ass`, `ass_time` (what explainer.py and truth.py use), copied byte for byte |
| `clip.py` (52 lines) | `archive/clip_burn_hooks.py` | `--burn-hooks` and its four flags, and the hooks.txt every run wrote (only `--burn-hooks` read it) |
| `edit2.py` | `archive/edit2.py` | edit engine v2 (PR 26), used only by engine v2 |
| `make_review.py`, `make_rating_page.py` | `archive/` | the October clipper's review and blind-rating pages |
| `eval.py`, `indexeval.py`, `vlmeval.py` | `eval/` | not archived: the held-out test's tools, now next to its keys and ratings. Run them from the repo's root: `python eval\eval.py <run>`, `python eval\vlmeval.py <runs>`, `python eval\indexeval.py <video>` |

The brief asked to keep `HOOK_BANNED` in the live helper: there is no `HOOK_BANNED` in the code. The hook rule truth.py
uses is `hooks.clean_hook` (emoji and control characters out), and that is kept.

Small changes the move needed in live files: `launch.render` and `render_one` lost the arguments only v1-v3 took
(`timing`, `narrated_render`, `action_render`, `synth`, `v2_render`, `v3_render`); `--engine` takes only `v4` (it was
the default) and any other engine is refused with a plain message; `--no-cold-open` stays on the command line (v4 never
made a cold open). Comments that named `make_review.py` and `edit2.py` now say where they went. `.claude/commands/
launch.md` no longer offers `--engine v3`. The eval tools find their keys next to themselves, and evaltest and vlmtest
put `eval/` on their path (without that, `import eval` finds the folder, an empty namespace).

Still dead and left alone (not part of this brief): `launch.pick_three` and `MIN_APART_S` (only launchtest calls it), and
truth.py's engine v2 and v3 rules (still checked by storytest and topictest, so they stay).

## Checks

Retired only where a check tested archived code. Where a check tested live code too, the live half stayed (split), or
the check was moved onto engine v4 (ported). The old form of every changed check is in archive/tests/.

Retired (67):

- hooktest (48, the burner): `hooks_txt_has_one_line_per_clip`, `typed_hooks_come_back`, `notepad_encodings_are_read`,
  `bad_hooks_txt_stops`, `ass_file_keeps_the_text_in_the_last_field`, `outline_style_is_the_pr12_banner`,
  `a_peak_after_the_hook_is_read`, `a_peak_that_is_no_number_stops`, `cold_open_window_stays_in_the_clip`,
  `zoom_stays_after_the_cold_open_and_inside_the_clip`, `two_lines_split_evenly`, `bigger_layout_wins_and_stays_in_the_box`,
  `too_long_does_not_fit`, `missing_font_is_reported`, `voice_span_ignores_silence_at_the_ends`,
  `duck_gain_has_the_right_shape`, `missing_hooks_txt_is_written_and_kept`, `burn_survives_plain_windows_settings`,
  `emoji_are_stripped_and_logged`, `no_typed_peak_means_no_cold_open_and_no_zoom`,
  `originals_are_untouched_and_finals_are_complete`, `nothing_to_do_is_a_byte_exact_copy`, `only_what_changes_is_reencoded`,
  `banner_is_there_from_frame_0_and_gone_after_3_s`, `game_ducks_only_while_the_voice_sounds`, `voice_is_on_top_and_on_time`,
  `clip_without_game_audio_gets_the_voice_alone`, `too_long_hook_stops_before_any_encode`,
  `an_open_final_and_stray_voice_files_are_explained`, `cold_open_plays_the_moment_first_then_the_whole_clip`,
  `cold_open_sound_stays_with_its_picture`, `banner_is_there_from_frame_0_of_the_cold_open`,
  `zoom_happens_once_around_the_peak`, `no_game_audio_still_gets_cold_open_and_zoom`,
  `no_cold_open_keeps_the_length_and_still_zooms`, `no_zoom_keeps_the_cold_open_and_does_not_zoom`,
  `both_off_is_the_pr12_path`, `banner_stays_still_during_the_zoom`, `full_banner_reaches_the_last_frame_of_a_cold_open_clip`,
  `voice_starts_at_frame_0_of_the_final_clip`, `sound_dips_briefly_at_the_cut`,
  `box_style_is_a_white_rounded_box_with_black_text`, `shadow_style_has_no_box`, `outline_style_still_draws`,
  `hook_duration_sets_how_long_the_banner_stays`, `bad_flags_stop`, `bad_peak_stops_before_any_encode`,
  `early_peak_warns_and_still_burns`
- storytest (9, engine v2 and edit2): `shots_are_slow_cuts_of_one_moment_in_time_order`,
  `a_named_thing_is_on_screen_within_half_a_second_of_its_word`, `the_first_two_seconds_show_the_setup`,
  `pops_land_on_their_words_and_every_long_gap_is_logged`, `overlays_and_breaks_must_explain`,
  `a_circle_follows_its_target_and_stops_when_lost`, `a_real_story_short_renders`, `only_an_f1_short_uses_the_other_side`,
  `the_v2_render_checks_timing_and_logs_the_story`
- spreadtest (5, make_rating_page.py): `a_clip_in_two_runs_comes_once`, `unrated_only_leaves_out_rated_clips`,
  `every_clip_stays_without_unrated_only`, `videos_stay_apart`, `page_shows_nothing_about_the_pick`
- topictest (3, engine v3): `engine_v3_makes_full_screen_shorts_and_checks_every_caption`,
  `engine_v3_refuses_cards_plain_clips_late_payoffs_and_used_footage`, `insets_are_timed_to_the_words_that_name_them`
- launchtest (2, engine v1's auto peak and v2's action clip): `an_auto_peak_must_come_from_evidence`,
  `an_action_clip_gets_its_hook_cold_open_music_and_a_safe_peak`

Split, the live half kept under a new name (3):

- hooktest `a_folder_with_no_scores_stops` -> `a_normal_clip_run_still_needs_a_video` (the `--burn-hooks` half retired)
- storytest `a_dry_run_stand_in_is_flagged_and_never_used_for_real` -> `a_dry_run_stand_in_is_flagged` (the half where
  engine v2's render refused the stand-in retired)
- topictest `the_hook_card_and_beats_for_lines_that_name_none` -> `the_hook_card_is_the_hook_in_capitals_on_2_or_3_short_lines`
  (`open_card_text`, which v4 uses, kept; the `auto_beats` half retired)

Ported from engine v1's stand-ins to a stand-in for `launch.render_v4` (`launchtest.stand_in_v4`), so what `render` and
`render_one` do round the engine (truth's rules first, the true-peak guard, upload.txt, title.txt, claims.txt,
render.json, the used footage, review.html) is still checked (3):

- launchtest `a_narrated_short_plays_its_moment_on_and_is_logged` -> `a_ready_short_writes_its_files_logs_its_footage_and_shows_on_the_page`
  (its v1 half, the footage playing on from beat to beat and script_resolved.json, retired)
- launchtest `a_short_that_breaks_a_rule_is_not_rendered_and_says_why` (same name)
- banktest `a_ready_render_is_rendered_not_posted` (same name)

Trimmed, an assertion about archived code taken out (2):

- explainertest `an_end_pill_names_the_channels_real_handle`: no longer checks edit2's refusal of a wrong handle or
  `launch.END_PILL`; explainer's refusal and the handle in examples, commands, launch.py and explainer.py stay
- runnertest `every_program_that_renders_or_indexes_asks_for_the_fast_ffmpeg`: edit2 left its list of programs

Counts (run_tests.py's `SUITES` and `MINIMUM` say the new ones): `--full` 723 -> 656, `--quick` 643 -> 598, `--ci`
625 -> 581. The same day's fix to `ps5_video_gets_the_range_fix` (its real-footage part is now its own
check, `the_real_ps5_recording_gets_the_range_fix`, that fails when test1.webm is missing) adds one: `--full` 657,
`--quick` 599, `--ci` 581.
hooktest went from 51 checks to 3, storytest from 16 to 7, spreadtest from 13 to 8, topictest from 24 to 21,
launchtest from 49 to 47.
