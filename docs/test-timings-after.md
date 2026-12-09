# Test timings after PR 31

Written by run_tests.py: each tier's part is replaced by its latest complete run. The seconds of a check that makes something other checks share (a render, a video) hold that too.

<!-- quick -->
## --quick: 702 checks in 4.0 min (Dec 09, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 1.0 | a_check_that_returns_a_tuple_can_fail (0.5 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.7 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.7 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.5 s) |
| banktest | .venv | 75/75 | 17.3 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.1 s) |
| memetest | .venv | 90/90 | 49.3 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (13.8 s) |
| indextest | .venv | 50/50 | 3.7 | e2e_sheets_are_cut_at_the_right_times (1.4 s) |
| shorttest | .venv | 83/83 | 80.1 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (7.2 s) |
| calibtest | .venv | 37/37 | 14.7 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.8 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.5 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 7/7 | 0.6 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.3 s) |
| hudtest | .venv | 9/9 | 2.5 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 27/27 | 4.5 | a_finished_profile_is_never_written_again_by_hand_either (1.5 s) |
| launchtest | .venv-tts | 47/47 | 6.8 | subtitle_sheets_cut_the_band_at_full_size (1.7 s) |
| topictest | .venv-tts | 19/19 | 5.6 | a_full_screen_clip_has_its_inset_only_in_its_window (1.3 s) |
| editortest | .venv-tts | 73/73 | 15.5 | render_punches_in_on_the_payoffs_shot_and_holds_it_over_the_replay (2.2 s) |
| explainertest | .venv-tts | 75/75 | 36.2 | dec8_b_the_top_banner_is_up_from_frame_0_to_until_s_inside_the_safe_area (8.1 s) |
| **all** | | **702** | **240.2** | |

Slowest checks:

- 13.8 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 8.1 s explainertest: dec8_b_the_top_banner_is_up_from_frame_0_to_until_s_inside_the_safe_area
- 7.2 s shorttest: make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed
- 6.8 s calibtest: gta6_stars_on_real_frames_and_the_robbery_camera_icon
- 6.2 s shorttest: dec1b_a_inside_approved_seconds_the_safety_question_s_phone_and_cutscene_answers_are_flags
- 6.0 s memetest: a_silent_a_humming_or_a_frozen_cut_is_not_a_live_start
- 5.9 s shorttest: dec1_1_approved_seconds_let_the_index_s_cutscene_and_phone_labels_through_inside_them_only
- 5.0 s shorttest: dec1_a_the_payoff_shot_and_every_shot_of_the_last_line_are_up_a_whole_second
- 4.6 s memetest: a_full_bleed_render_has_its_caption_on_the_first_and_last_frames
- 4.5 s shorttest: make_short_checks_the_owners_gameplay_like_footage_short_and_records_it_unlocked
<!-- /quick -->

<!-- full -->
## --full: 764 checks in 10.6 min (Dec 09, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 0.8 | a_check_that_returns_a_tuple_can_fail (0.5 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.1 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.7 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.5 s) |
| banktest | .venv | 75/75 | 16.8 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.1 s) |
| memetest | .venv | 92/92 | 68.6 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (13.6 s) |
| indextest | .venv | 50/50 | 3.5 | e2e_sheets_are_cut_at_the_right_times (1.3 s) |
| shorttest | .venv | 83/83 | 78.0 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (6.9 s) |
| calibtest | .venv | 40/40 | 29.8 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.7 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.4 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 7/7 | 0.6 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.3 s) |
| hudtest | .venv | 9/9 | 2.5 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 32/32 | 17.4 | bars_are_found_with_no_hint_and_the_hud_on_under_half_the_time (8.6 s) |
| launchtest | .venv-tts | 47/47 | 6.5 | subtitle_sheets_cut_the_band_at_full_size (1.6 s) |
| topictest | .venv-tts | 21/21 | 16.1 | hud6_reads_a_made_up_recording_and_finds_the_changes (5.7 s) |
| editortest | .venv-tts | 83/83 | 156.2 | end_to_end_a_v4_short_with_its_replay (45.5 s) |
| explainertest | .venv-tts | 112/112 | 221.8 | payoff_first_opens_on_the_payoff_on_real_frames (26.9 s) |
| selftest | .venv | 3/3 | 14.7 | 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s) (14.1 s) |
| **all** | | **764** | **635.4** | |

Slowest checks:

- 45.5 s editortest: end_to_end_a_v4_short_with_its_replay
- 42.7 s editortest: end_to_end_a_v4_short_names_its_payoff
- 26.9 s explainertest: payoff_first_opens_on_the_payoff_on_real_frames
- 20.4 s explainertest: look_render_has_no_black_screen
- 18.1 s editortest: a_short_whose_hook_is_misheard_fails_and_one_heard_right_is_ready
- 17.9 s editortest: the_render_fails_on_the_clean_voice_and_only_flags_the_mix
- 15.5 s explainertest: beats_render_lock_on_follows_the_zoom
- 14.1 s selftest: 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s)
- 13.6 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 12.1 s explainertest: banner_and_pill_stay_in_the_safe_area
<!-- /full -->
