# Test timings after PR 31

Written by run_tests.py: each tier's part is replaced by its latest complete run. The seconds of a check that makes something other checks share (a render, a video) hold that too.

<!-- quick -->
## --quick: 615 checks in 2.8 min (Nov 30, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 12/12 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.3 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 73/73 | 16.2 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.0 s) |
| memetest | .venv | 60/60 | 39.5 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (12.9 s) |
| indextest | .venv | 50/50 | 3.4 | e2e_sheets_are_cut_at_the_right_times (1.2 s) |
| shorttest | .venv | 58/58 | 35.6 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (6.7 s) |
| calibtest | .venv | 37/37 | 13.9 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.5 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| hudtest | .venv | 9/9 | 2.3 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 27/27 | 4.1 | a_finished_profile_is_never_written_again_by_hand_either (1.3 s) |
| launchtest | .venv-tts | 47/47 | 5.9 | subtitle_sheets_cut_the_band_at_full_size (1.5 s) |
| topictest | .venv-tts | 19/19 | 5.0 | a_full_screen_clip_has_its_inset_only_in_its_window (1.2 s) |
| storytest | .venv-tts | 7/7 | 0.2 | a_story_short_that_keeps_the_rules_passes (0.1 s) |
| editortest | .venv-tts | 71/71 | 14.8 | render_punches_in_on_the_payoffs_shot_and_holds_it_over_the_replay (2.1 s) |
| explainertest | .venv-tts | 60/60 | 27.0 | text_stays_in_the_safe_area (3.6 s) |
| **all** | | **615** | **170.4** | |

Slowest checks:

- 12.9 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 6.7 s shorttest: make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed
- 6.5 s calibtest: gta6_stars_on_real_frames_and_the_robbery_camera_icon
- 5.5 s memetest: a_silent_a_humming_or_a_frozen_cut_is_not_a_live_start
- 4.3 s memetest: a_full_bleed_render_has_its_caption_on_the_first_and_last_frames
- 4.3 s shorttest: make_short_checks_the_owners_gameplay_like_footage_short_and_records_it_unlocked
- 3.9 s shorttest: a_payoff_first_render_that_does_not_open_on_the_payoff_is_not_ready
- 3.7 s memetest: a_length_that_is_not_whole_frames_keeps_every_frame
- 3.6 s memetest: a_letterbox_render_keeps_black_bars_and_the_caption_in_the_top_bar
- 3.6 s memetest: a_punch_in_zooms_toward_the_subject_by_its_factor
<!-- /quick -->

<!-- full -->
## --full: 674 checks in 8.4 min (Nov 30, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 12/12 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.3 s) |
| evaltest | .venv | 21/21 | 0.0 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 8/8 | 0.2 | v10_caps_the_chase_and_spreads (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 73/73 | 16.2 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.0 s) |
| memetest | .venv | 61/61 | 48.1 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (12.8 s) |
| indextest | .venv | 50/50 | 3.4 | e2e_sheets_are_cut_at_the_right_times (1.2 s) |
| shorttest | .venv | 58/58 | 35.2 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (6.6 s) |
| calibtest | .venv | 40/40 | 28.6 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.4 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| hudtest | .venv | 9/9 | 2.3 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 32/32 | 16.6 | bars_are_found_with_no_hint_and_the_hud_on_under_half_the_time (8.4 s) |
| launchtest | .venv-tts | 47/47 | 5.9 | subtitle_sheets_cut_the_band_at_full_size (1.5 s) |
| topictest | .venv-tts | 21/21 | 15.3 | hud6_reads_a_made_up_recording_and_finds_the_changes (5.5 s) |
| storytest | .venv-tts | 7/7 | 0.2 | a_story_short_that_keeps_the_rules_passes (0.1 s) |
| editortest | .venv-tts | 81/81 | 139.3 | end_to_end_a_v4_short_with_its_replay (39.7 s) |
| explainertest | .venv-tts | 95/95 | 179.1 | payoff_first_opens_on_the_payoff_on_real_frames (24.7 s) |
| selftest | .venv | 3/3 | 14.3 | 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s) (13.8 s) |
| **all** | | **674** | **506.9** | |

Slowest checks:

- 39.7 s editortest: end_to_end_a_v4_short_with_its_replay
- 38.4 s editortest: end_to_end_a_v4_short_names_its_payoff
- 24.7 s explainertest: payoff_first_opens_on_the_payoff_on_real_frames
- 17.8 s explainertest: look_render_has_no_black_screen
- 16.4 s editortest: the_render_fails_on_the_clean_voice_and_only_flags_the_mix
- 16.4 s editortest: a_short_whose_hook_is_misheard_fails_and_one_heard_right_is_ready
- 14.2 s explainertest: beats_render_lock_on_follows_the_zoom
- 13.8 s selftest: 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s)
- 12.8 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 10.8 s explainertest: banner_and_pill_stay_in_the_safe_area
<!-- /full -->
