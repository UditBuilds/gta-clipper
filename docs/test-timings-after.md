# Test timings after PR 31

Written by run_tests.py: each tier's part is replaced by its latest complete run. The seconds of a check that makes something other checks share (a render, a video) hold that too.

<!-- quick -->
## --quick: 643 checks in 3.1 min (Nov 29, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 12/12 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.3 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 13/13 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 73/73 | 19.1 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.2 s) |
| memetest | .venv | 54/54 | 39.8 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (12.9 s) |
| indextest | .venv | 50/50 | 3.4 | e2e_sheets_are_cut_at_the_right_times (1.2 s) |
| shorttest | .venv | 49/49 | 21.3 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (6.7 s) |
| calibtest | .venv | 37/37 | 13.9 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.5 s) |
| hooktest | .venv | 33/33 | 19.2 | missing_hooks_txt_is_written_and_kept (9.6 s) |
| hudtest | .venv | 9/9 | 2.3 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 27/27 | 4.1 | a_finished_profile_is_never_written_again_by_hand_either (1.3 s) |
| launchtest | .venv-tts | 48/48 | 6.1 | subtitle_sheets_cut_the_band_at_full_size (1.4 s) |
| topictest | .venv-tts | 20/20 | 5.1 | a_full_screen_clip_has_its_inset_only_in_its_window (1.2 s) |
| storytest | .venv-tts | 15/15 | 7.2 | shots_are_slow_cuts_of_one_moment_in_time_order (5.8 s) |
| editortest | .venv-tts | 71/71 | 15.3 | render_punches_in_on_the_payoffs_shot_and_holds_it_over_the_replay (2.1 s) |
| explainertest | .venv-tts | 58/58 | 27.0 | text_stays_in_the_safe_area (3.6 s) |
| **all** | | **643** | **186.0** | |

Slowest checks:

- 12.9 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 9.6 s hooktest: missing_hooks_txt_is_written_and_kept
- 6.7 s shorttest: make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed
- 6.5 s calibtest: gta6_stars_on_real_frames_and_the_robbery_camera_icon
- 5.8 s storytest: shots_are_slow_cuts_of_one_moment_in_time_order
- 5.7 s memetest: a_silent_a_humming_or_a_frozen_cut_is_not_a_live_start
- 4.4 s memetest: a_full_bleed_render_has_its_caption_on_the_first_and_last_frames
- 4.3 s shorttest: make_short_checks_the_owners_gameplay_like_footage_short_and_records_it_unlocked
- 3.9 s hooktest: bigger_layout_wins_and_stays_in_the_box
- 3.7 s memetest: a_length_that_is_not_whole_frames_keeps_every_frame
<!-- /quick -->

<!-- full -->
## --full: 723 checks in 10.0 min (Nov 29, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 12/12 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.3 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 13/13 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 73/73 | 16.4 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.0 s) |
| memetest | .venv | 55/55 | 48.2 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (12.9 s) |
| indextest | .venv | 50/50 | 3.4 | e2e_sheets_are_cut_at_the_right_times (1.2 s) |
| shorttest | .venv | 49/49 | 21.3 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (6.8 s) |
| calibtest | .venv | 40/40 | 28.9 | stars_found_in_made_up_star_rows (6.5 s) |
| hooktest | .venv | 51/51 | 67.1 | missing_hooks_txt_is_written_and_kept (9.5 s) |
| hudtest | .venv | 9/9 | 2.3 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 32/32 | 17.0 | bars_are_found_with_no_hint_and_the_hud_on_under_half_the_time (8.4 s) |
| launchtest | .venv-tts | 49/49 | 25.9 | an_action_clip_gets_its_hook_cold_open_music_and_a_safe_peak (19.7 s) |
| topictest | .venv-tts | 24/24 | 36.8 | engine_v3_makes_full_screen_shorts_and_checks_every_caption (18.4 s) |
| storytest | .venv-tts | 16/16 | 20.3 | a_real_story_short_renders (13.0 s) |
| editortest | .venv-tts | 81/81 | 140.6 | end_to_end_a_v4_short_with_its_replay (40.2 s) |
| explainertest | .venv-tts | 92/92 | 156.8 | look_render_has_no_black_screen (18.0 s) |
| selftest | .venv | 3/3 | 14.3 | 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s) (13.7 s) |
| **all** | | **723** | **601.6** | |

Slowest checks:

- 40.2 s editortest: end_to_end_a_v4_short_with_its_replay
- 37.9 s editortest: end_to_end_a_v4_short_names_its_payoff
- 19.7 s launchtest: an_action_clip_gets_its_hook_cold_open_music_and_a_safe_peak
- 18.4 s topictest: engine_v3_makes_full_screen_shorts_and_checks_every_caption
- 18.0 s explainertest: look_render_has_no_black_screen
- 16.5 s editortest: the_render_fails_on_the_clean_voice_and_only_flags_the_mix
- 16.5 s editortest: a_short_whose_hook_is_misheard_fails_and_one_heard_right_is_ready
- 14.0 s explainertest: beats_render_lock_on_follows_the_zoom
- 13.7 s selftest: 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s)
- 13.0 s storytest: a_real_story_short_renders
<!-- /full -->
