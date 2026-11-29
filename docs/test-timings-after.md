# Test timings after PR 31

Written by run_tests.py: each tier's part is replaced by its latest complete run. The seconds of a check that makes something other checks share (a render, a video) hold that too.

<!-- quick -->
## --quick: 627 checks in 2.7 min (Nov 28, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 11/11 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.3 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 13/13 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 70/70 | 16.6 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.0 s) |
| memetest | .venv | 48/48 | 21.7 | a_full_bleed_render_has_its_caption_on_the_first_and_last_frames (4.7 s) |
| indextest | .venv | 49/49 | 3.5 | e2e_sheets_are_cut_at_the_right_times (1.3 s) |
| shorttest | .venv | 45/45 | 10.2 | every_picture_on_the_picks_sheet_must_get_on_screen (1.4 s) |
| calibtest | .venv | 37/37 | 14.9 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.8 s) |
| hooktest | .venv | 33/33 | 19.9 | missing_hooks_txt_is_written_and_kept (9.9 s) |
| hudtest | .venv | 9/9 | 2.4 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 27/27 | 4.5 | a_finished_profile_is_never_written_again_by_hand_either (1.6 s) |
| launchtest | .venv-tts | 48/48 | 7.1 | subtitle_sheets_cut_the_band_at_full_size (1.8 s) |
| topictest | .venv-tts | 20/20 | 5.6 | a_full_screen_clip_has_its_inset_only_in_its_window (1.3 s) |
| storytest | .venv-tts | 15/15 | 7.9 | shots_are_slow_cuts_of_one_moment_in_time_order (6.4 s) |
| editortest | .venv-tts | 71/71 | 16.2 | render_punches_in_on_the_payoffs_shot_and_holds_it_over_the_replay (2.3 s) |
| explainertest | .venv-tts | 57/57 | 28.3 | text_stays_in_the_safe_area (3.7 s) |
| **all** | | **627** | **161.1** | |

Slowest checks:

- 9.9 s hooktest: missing_hooks_txt_is_written_and_kept
- 6.8 s calibtest: gta6_stars_on_real_frames_and_the_robbery_camera_icon
- 6.4 s storytest: shots_are_slow_cuts_of_one_moment_in_time_order
- 4.7 s memetest: a_full_bleed_render_has_its_caption_on_the_first_and_last_frames
- 4.1 s memetest: a_length_that_is_not_whole_frames_keeps_every_frame
- 4.0 s hooktest: bigger_layout_wins_and_stays_in_the_box
- 3.8 s memetest: a_letterbox_render_keeps_black_bars_and_the_caption_in_the_top_bar
- 3.8 s memetest: a_punch_in_zooms_toward_the_subject_by_its_factor
- 3.8 s memetest: a_replay_jumps_back_and_plays_at_half_speed
- 3.7 s explainertest: text_stays_in_the_safe_area
<!-- /quick -->

<!-- full -->
## --full: 707 checks in 12.3 min (Nov 29, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 11/11 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.3 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 13/13 | 0.3 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.8 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 70/70 | 17.2 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.1 s) |
| memetest | .venv | 49/49 | 28.8 | the_measured_first_second_fires_on_a_real_dead_start_and_passes_samples_1_and_2 (8.8 s) |
| indextest | .venv | 49/49 | 3.4 | e2e_sheets_are_cut_at_the_right_times (1.2 s) |
| shorttest | .venv | 45/45 | 9.6 | every_picture_on_the_picks_sheet_must_get_on_screen (1.4 s) |
| calibtest | .venv | 40/40 | 28.9 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.5 s) |
| hooktest | .venv | 51/51 | 67.1 | missing_hooks_txt_is_written_and_kept (9.6 s) |
| hudtest | .venv | 9/9 | 2.4 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 32/32 | 17.1 | bars_are_found_with_no_hint_and_the_hud_on_under_half_the_time (8.7 s) |
| launchtest | .venv-tts | 49/49 | 25.8 | an_action_clip_gets_its_hook_cold_open_music_and_a_safe_peak (19.7 s) |
| topictest | .venv-tts | 24/24 | 36.9 | engine_v3_makes_full_screen_shorts_and_checks_every_caption (18.5 s) |
| storytest | .venv-tts | 16/16 | 20.5 | a_real_story_short_renders (13.0 s) |
| editortest | .venv-tts | 81/81 | 308.0 | end_to_end_a_v4_short_names_its_payoff (206.6 s) |
| explainertest | .venv-tts | 91/91 | 154.2 | look_render_has_no_black_screen (17.8 s) |
| selftest | .venv | 3/3 | 14.3 | 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s) (13.8 s) |
| **all** | | **707** | **736.5** | |

Slowest checks:

- 206.6 s editortest: end_to_end_a_v4_short_names_its_payoff
- 39.8 s editortest: end_to_end_a_v4_short_with_its_replay
- 19.7 s launchtest: an_action_clip_gets_its_hook_cold_open_music_and_a_safe_peak
- 18.5 s topictest: engine_v3_makes_full_screen_shorts_and_checks_every_caption
- 17.8 s explainertest: look_render_has_no_black_screen
- 16.4 s editortest: the_render_fails_on_the_clean_voice_and_only_flags_the_mix
- 16.4 s editortest: a_short_whose_hook_is_misheard_fails_and_one_heard_right_is_ready
- 13.9 s explainertest: beats_render_lock_on_follows_the_zoom
- 13.8 s selftest: 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s)
- 13.0 s storytest: a_real_story_short_renders
<!-- /full -->
