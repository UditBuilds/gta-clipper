# Test timings after PR 31

Written by run_tests.py: each tier's part is replaced by its latest complete run. The seconds of a check that makes something other checks share (a render, a video) hold that too.

<!-- quick -->
## --quick: 935 checks in 7.0 min (Dec 18, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 1.1 | a_check_that_returns_a_tuple_can_fail (0.6 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.1 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.7 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.7 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 106/106 | 46.7 | the_new_payoffs_go_all_the_way_to_a_pick (12.3 s) |
| memetest | .venv | 99/99 | 52.3 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (14.6 s) |
| indextest | .venv | 64/64 | 6.5 | e2e_sheets_are_cut_at_the_right_times (1.5 s) |
| shorttest | .venv | 99/99 | 110.8 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (8.1 s) |
| calibtest | .venv | 37/37 | 14.7 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.9 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.6 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 8/8 | 1.0 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.6 s) |
| guardtest | .venv | 29/29 | 5.5 | the_dec_15_case_is_refused_before_any_file_changes (0.5 s) |
| cutpacktest | .venv-tts | 17/17 | 16.1 | a_pack_holds_every_file_and_pack_md_says_what_they_are (3.1 s) |
| scouttest | .venv-tts | 19/19 | 9.0 | a_day_picks_its_files_by_the_time_in_their_names (3.3 s) |
| hudtest | .venv | 9/9 | 2.5 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 29/29 | 5.6 | a_finished_profile_is_never_written_again_by_hand_either (1.5 s) |
| launchtest | .venv-tts | 47/47 | 25.5 | a_failed_calibration_runs_the_whole_night_without_hud (10.2 s) |
| topictest | .venv-tts | 19/19 | 5.5 | a_full_screen_clip_has_its_inset_only_in_its_window (1.2 s) |
| editortest | .venv-tts | 73/73 | 16.0 | the_first_second_must_show_the_subject (2.3 s) |
| checktest | .venv-tts | 10/10 | 6.8 | a_locked_shot_fails_the_check (1.7 s) |
| seriestest | .venv-tts | 75/75 | 49.3 | the_dark_limit_is_the_darkest_opening_the_owner_posted (5.9 s) |
| tagtest | .venv-tts | 10/10 | 6.5 | night_gameplay_is_not_a_loading_or_black_screen (1.9 s) |
| explainertest | .venv-tts | 75/75 | 35.3 | dec8_b_the_top_banner_is_up_from_frame_0_to_until_s_inside_the_safe_area (7.9 s) |
| **all** | | **935** | **419.1** | |

Slowest checks:

- 14.6 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 12.3 s banktest: the_new_payoffs_go_all_the_way_to_a_pick
- 10.2 s launchtest: a_failed_calibration_runs_the_whole_night_without_hud
- 8.1 s shorttest: make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed
- 7.9 s explainertest: dec8_b_the_top_banner_is_up_from_frame_0_to_until_s_inside_the_safe_area
- 7.0 s shorttest: dec1_1_approved_seconds_let_the_index_s_cutscene_and_phone_labels_through_inside_them_only
- 6.9 s calibtest: gta6_stars_on_real_frames_and_the_robbery_camera_icon
- 6.4 s shorttest: dec1b_a_inside_approved_seconds_the_safety_question_s_phone_and_cutscene_answers_are_flags
- 6.1 s memetest: a_silent_a_humming_or_a_frozen_cut_is_not_a_live_start
- 5.9 s seriestest: the_dark_limit_is_the_darkest_opening_the_owner_posted
<!-- /quick -->

<!-- full -->
## --full: 777 checks in 10.4 min (Dec 11, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 0.8 | a_check_that_returns_a_tuple_can_fail (0.4 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 8/8 | 0.2 | v10_caps_the_chase_and_spreads (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 79/79 | 22.3 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.0 s) |
| memetest | .venv | 93/93 | 68.5 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (13.4 s) |
| indextest | .venv | 57/57 | 4.8 | e2e_sheets_are_cut_at_the_right_times (1.3 s) |
| shorttest | .venv | 83/83 | 78.4 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (7.0 s) |
| calibtest | .venv | 40/40 | 29.7 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.7 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.4 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 7/7 | 0.5 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.3 s) |
| hudtest | .venv | 9/9 | 2.5 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 33/33 | 17.4 | bars_are_found_with_no_hint_and_the_hud_on_under_half_the_time (8.4 s) |
| launchtest | .venv-tts | 47/47 | 6.5 | subtitle_sheets_cut_the_band_at_full_size (1.5 s) |
| topictest | .venv-tts | 21/21 | 16.0 | hud6_reads_a_made_up_recording_and_finds_the_changes (5.6 s) |
| editortest | .venv-tts | 83/83 | 152.2 | end_to_end_a_v4_short_with_its_replay (43.6 s) |
| explainertest | .venv-tts | 112/112 | 206.3 | payoff_first_opens_on_the_payoff_on_real_frames (25.8 s) |
| selftest | .venv | 3/3 | 14.4 | 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s) (13.9 s) |
| **all** | | **777** | **622.1** | |

Slowest checks:

- 43.6 s editortest: end_to_end_a_v4_short_with_its_replay
- 42.4 s editortest: end_to_end_a_v4_short_names_its_payoff
- 25.8 s explainertest: payoff_first_opens_on_the_payoff_on_real_frames
- 19.4 s explainertest: look_render_has_no_black_screen
- 17.8 s editortest: a_short_whose_hook_is_misheard_fails_and_one_heard_right_is_ready
- 17.4 s editortest: the_render_fails_on_the_clean_voice_and_only_flags_the_mix
- 14.9 s explainertest: beats_render_lock_on_follows_the_zoom
- 13.9 s selftest: 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s)
- 13.4 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 11.3 s memetest: an_event_renders_end_to_end_with_what_it_showed
<!-- /full -->
