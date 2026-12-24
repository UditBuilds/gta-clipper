# Test timings after PR 31

Written by run_tests.py: each tier's part is replaced by its latest complete run. The seconds of a check that makes something other checks share (a render, a video) hold that too.

<!-- quick -->
## --quick: 1015 checks in 9.0 min (Dec 23, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 1.1 | a_check_that_returns_a_tuple_can_fail (0.6 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.1 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.7 | stars_options_stop_clip_py_at_once (0.4 s) |
| varietytest | .venv | 14/14 | 0.7 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 106/106 | 41.3 | the_new_payoffs_go_all_the_way_to_a_pick (10.6 s) |
| memetest | .venv | 99/99 | 45.9 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (12.8 s) |
| indextest | .venv | 64/64 | 5.8 | e2e_sheets_are_cut_at_the_right_times (1.2 s) |
| shorttest | .venv | 101/101 | 105.6 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (7.3 s) |
| calibtest | .venv | 37/37 | 13.9 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.5 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.6 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 8/8 | 0.8 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.5 s) |
| guardtest | .venv | 29/29 | 5.2 | the_dec_15_case_is_refused_before_any_file_changes (0.5 s) |
| cutpacktest | .venv-tts | 17/17 | 14.5 | a_pack_holds_every_file_and_pack_md_says_what_they_are (2.6 s) |
| scouttest | .venv-tts | 19/19 | 8.0 | a_day_picks_its_files_by_the_time_in_their_names (2.7 s) |
| hudtest | .venv | 9/9 | 2.4 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 29/29 | 5.3 | a_finished_profile_is_never_written_again_by_hand_either (1.3 s) |
| launchtest | .venv-tts | 47/47 | 23.8 | a_failed_calibration_runs_the_whole_night_without_hud (9.8 s) |
| topictest | .venv-tts | 19/19 | 5.1 | a_full_screen_clip_has_its_inset_only_in_its_window (1.2 s) |
| editortest | .venv-tts | 73/73 | 14.7 | render_punches_in_on_the_payoffs_shot_and_holds_it_over_the_replay (2.1 s) |
| checktest | .venv-tts | 10/10 | 7.2 | a_locked_shot_fails_the_check (1.7 s) |
| seriestest | .venv-tts | 81/81 | 54.2 | the_dark_limit_is_the_darkest_opening_the_owner_posted (7.8 s) |
| previewtest | .venv-tts | 13/13 | 22.0 | what_the_safety_question_and_the_banks_list_say_is_listed_too (6.0 s) |
| checkpacktest | .venv-tts | 8/8 | 13.9 | the_frames_are_720_wide_ten_a_second_then_two (3.5 s) |
| stopstest | .venv-tts | 16/16 | 42.8 | a_blurred_subtitle_band_you_can_see_stops (5.4 s) |
| tagtest | .venv-tts | 10/10 | 6.1 | night_gameplay_is_not_a_loading_or_black_screen (1.8 s) |
| watchtest | .venv | 32/32 | 66.2 | without_a_ranking_the_scores_decide (6.7 s) |
| explainertest | .venv-tts | 78/78 | 34.1 | dec8_b_the_top_banner_is_up_from_frame_0_to_until_s_inside_the_safe_area (7.8 s) |
| **all** | | **1015** | **542.3** | |

Slowest checks:

- 12.8 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 10.6 s banktest: the_new_payoffs_go_all_the_way_to_a_pick
- 9.8 s launchtest: a_failed_calibration_runs_the_whole_night_without_hud
- 7.8 s seriestest: the_dark_limit_is_the_darkest_opening_the_owner_posted
- 7.8 s explainertest: dec8_b_the_top_banner_is_up_from_frame_0_to_until_s_inside_the_safe_area
- 7.3 s shorttest: make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed
- 6.7 s watchtest: without_a_ranking_the_scores_decide
- 6.5 s calibtest: gta6_stars_on_real_frames_and_the_robbery_camera_icon
- 6.1 s watchtest: a_call_that_outlives_the_program_is_waited_for
- 6.0 s previewtest: what_the_safety_question_and_the_banks_list_say_is_listed_too
<!-- /quick -->

<!-- full -->
## --full: 1106 checks in 18.2 min (Dec 24, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 1.1 | a_check_that_returns_a_tuple_can_fail (0.6 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.1 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.7 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 106/106 | 42.9 | the_new_payoffs_go_all_the_way_to_a_pick (10.9 s) |
| memetest | .venv | 101/101 | 68.2 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (13.4 s) |
| indextest | .venv | 64/64 | 6.1 | e2e_sheets_are_cut_at_the_right_times (1.3 s) |
| shorttest | .venv | 101/101 | 111.9 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (7.7 s) |
| calibtest | .venv | 40/40 | 29.8 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.8 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.6 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 8/8 | 1.0 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.6 s) |
| guardtest | .venv | 29/29 | 5.4 | the_dec_15_case_is_refused_before_any_file_changes (0.5 s) |
| cutpacktest | .venv-tts | 17/17 | 16.2 | a_pack_holds_every_file_and_pack_md_says_what_they_are (3.1 s) |
| scouttest | .venv-tts | 19/19 | 8.8 | a_day_picks_its_files_by_the_time_in_their_names (3.1 s) |
| hudtest | .venv | 9/9 | 2.5 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 34/34 | 18.7 | bars_are_found_with_no_hint_and_the_hud_on_under_half_the_time (8.5 s) |
| launchtest | .venv-tts | 47/47 | 25.2 | a_failed_calibration_runs_the_whole_night_without_hud (10.2 s) |
| topictest | .venv-tts | 21/21 | 16.0 | hud6_reads_a_made_up_recording_and_finds_the_changes (5.6 s) |
| editortest | .venv-tts | 83/83 | 150.0 | end_to_end_a_v4_short_with_its_replay (43.0 s) |
| checktest | .venv-tts | 10/10 | 7.5 | a_locked_shot_fails_the_check (1.8 s) |
| seriestest | .venv-tts | 82/82 | 70.8 | a_real_render_lets_the_game_speak (13.3 s) |
| previewtest | .venv-tts | 13/13 | 23.3 | what_the_safety_question_and_the_banks_list_say_is_listed_too (6.4 s) |
| checkpacktest | .venv-tts | 8/8 | 15.2 | the_frames_are_720_wide_ten_a_second_then_two (3.8 s) |
| stopstest | .venv-tts | 16/16 | 45.2 | no_posted_short_starts_too_dark (5.8 s) |
| tagtest | .venv-tts | 10/10 | 7.4 | night_gameplay_is_not_a_loading_or_black_screen (2.2 s) |
| watchtest | .venv | 60/60 | 184.5 | a_clip_goes_into_at_most_two_calls (15.1 s) |
| explainertest | .venv-tts | 115/115 | 218.4 | payoff_first_opens_on_the_payoff_on_real_frames (30.6 s) |
| selftest | .venv | 3/3 | 14.5 | 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s) (14.0 s) |
| **all** | | **1106** | **1093.1** | |

Slowest checks:

- 43.0 s editortest: end_to_end_a_v4_short_with_its_replay
- 41.3 s editortest: end_to_end_a_v4_short_names_its_payoff
- 30.6 s explainertest: payoff_first_opens_on_the_payoff_on_real_frames
- 19.6 s explainertest: look_render_has_no_black_screen
- 17.9 s editortest: a_short_whose_hook_is_misheard_fails_and_one_heard_right_is_ready
- 17.6 s editortest: the_render_fails_on_the_clean_voice_and_only_flags_the_mix
- 15.1 s watchtest: a_clip_goes_into_at_most_two_calls
- 14.5 s explainertest: beats_render_lock_on_follows_the_zoom
- 14.0 s selftest: 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s)
- 13.4 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
<!-- /full -->
