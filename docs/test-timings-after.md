# Test timings after PR 31

Written by run_tests.py: each tier's part is replaced by its latest complete run. The seconds of a check that makes something other checks share (a render, a video) hold that too.

<!-- quick -->
## --quick: 1044 checks in 11.5 min (Dec 24, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 1.1 | a_check_that_returns_a_tuple_can_fail (0.6 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.1 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.7 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 106/106 | 44.2 | the_new_payoffs_go_all_the_way_to_a_pick (11.2 s) |
| memetest | .venv | 99/99 | 49.0 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (13.5 s) |
| indextest | .venv | 64/64 | 6.1 | e2e_sheets_are_cut_at_the_right_times (1.3 s) |
| shorttest | .venv | 101/101 | 113.4 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (7.8 s) |
| calibtest | .venv | 37/37 | 14.5 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.7 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.7 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 8/8 | 1.1 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.7 s) |
| guardtest | .venv | 29/29 | 5.4 | the_dec_15_case_is_refused_before_any_file_changes (0.5 s) |
| cutpacktest | .venv-tts | 17/17 | 16.0 | a_pack_holds_every_file_and_pack_md_says_what_they_are (2.9 s) |
| scouttest | .venv-tts | 19/19 | 9.2 | a_day_picks_its_files_by_the_time_in_their_names (3.3 s) |
| hudtest | .venv | 9/9 | 2.5 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 29/29 | 5.7 | a_finished_profile_is_never_written_again_by_hand_either (1.5 s) |
| launchtest | .venv-tts | 47/47 | 26.3 | a_failed_calibration_runs_the_whole_night_without_hud (10.3 s) |
| topictest | .venv-tts | 19/19 | 5.5 | a_full_screen_clip_has_its_inset_only_in_its_window (1.2 s) |
| editortest | .venv-tts | 73/73 | 15.6 | render_punches_in_on_the_payoffs_shot_and_holds_it_over_the_replay (2.2 s) |
| checktest | .venv-tts | 10/10 | 7.6 | a_locked_shot_fails_the_check (1.8 s) |
| seriestest | .venv-tts | 81/81 | 58.7 | the_dark_limit_is_the_darkest_opening_the_owner_posted (8.8 s) |
| previewtest | .venv-tts | 13/13 | 24.0 | what_the_safety_question_and_the_banks_list_say_is_listed_too (6.5 s) |
| checkpacktest | .venv-tts | 8/8 | 15.7 | the_frames_are_720_wide_ten_a_second_then_two (3.8 s) |
| stopstest | .venv-tts | 16/16 | 45.7 | a_blurred_subtitle_band_you_can_see_stops (5.8 s) |
| tagtest | .venv-tts | 10/10 | 6.5 | night_gameplay_is_not_a_loading_or_black_screen (1.9 s) |
| watchtest | .venv | 61/61 | 178.0 | a_clip_goes_into_at_most_two_calls (14.0 s) |
| explainertest | .venv-tts | 78/78 | 35.6 | dec8_b_the_top_banner_is_up_from_frame_0_to_until_s_inside_the_safe_area (8.0 s) |
| **all** | | **1044** | **689.8** | |

Slowest checks:

- 14.0 s watchtest: a_clip_goes_into_at_most_two_calls
- 13.5 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 11.2 s banktest: the_new_payoffs_go_all_the_way_to_a_pick
- 10.5 s watchtest: a_ranking_that_is_missing_costs_no_second_call
- 10.3 s launchtest: a_failed_calibration_runs_the_whole_night_without_hud
- 9.5 s watchtest: clips_n_is_a_limit_for_this_run
- 8.8 s seriestest: the_dark_limit_is_the_darkest_opening_the_owner_posted
- 8.0 s explainertest: dec8_b_the_top_banner_is_up_from_frame_0_to_until_s_inside_the_safe_area
- 7.8 s shorttest: make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed
- 7.5 s watchtest: a_long_pause_at_the_end_is_never_watched
<!-- /quick -->

<!-- full -->
## --full: 1110 checks in 18.4 min (Dec 25, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 1.1 | a_check_that_returns_a_tuple_can_fail (0.6 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.1 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.7 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.5 s) |
| banktest | .venv | 106/106 | 45.9 | the_new_payoffs_go_all_the_way_to_a_pick (13.2 s) |
| memetest | .venv | 101/101 | 69.0 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (13.4 s) |
| indextest | .venv | 64/64 | 6.1 | e2e_sheets_are_cut_at_the_right_times (1.3 s) |
| shorttest | .venv | 101/101 | 112.8 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (7.7 s) |
| calibtest | .venv | 40/40 | 30.0 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.8 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.7 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 8/8 | 1.1 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.7 s) |
| guardtest | .venv | 29/29 | 5.5 | the_dec_15_case_is_refused_before_any_file_changes (0.5 s) |
| cutpacktest | .venv-tts | 17/17 | 17.4 | a_span_over_a_minute_gets_more_sheets (4.1 s) |
| scouttest | .venv-tts | 19/19 | 9.0 | a_day_picks_its_files_by_the_time_in_their_names (3.3 s) |
| hudtest | .venv | 9/9 | 2.5 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 34/34 | 19.0 | bars_are_found_with_no_hint_and_the_hud_on_under_half_the_time (8.5 s) |
| launchtest | .venv-tts | 47/47 | 31.2 | a_failed_calibration_runs_the_whole_night_without_hud (12.2 s) |
| topictest | .venv-tts | 21/21 | 16.2 | hud6_reads_a_made_up_recording_and_finds_the_changes (5.7 s) |
| editortest | .venv-tts | 83/83 | 151.2 | end_to_end_a_v4_short_with_its_replay (43.6 s) |
| checktest | .venv-tts | 10/10 | 7.7 | a_locked_shot_fails_the_check (1.8 s) |
| seriestest | .venv-tts | 85/85 | 76.3 | a_real_render_lets_the_game_speak (12.9 s) |
| previewtest | .venv-tts | 13/13 | 24.1 | what_the_safety_question_and_the_banks_list_say_is_listed_too (6.6 s) |
| checkpacktest | .venv-tts | 8/8 | 15.7 | the_frames_are_720_wide_ten_a_second_then_two (3.9 s) |
| stopstest | .venv-tts | 16/16 | 46.2 | no_posted_short_starts_too_dark (6.2 s) |
| tagtest | .venv-tts | 10/10 | 6.7 | night_gameplay_is_not_a_loading_or_black_screen (2.0 s) |
| watchtest | .venv | 61/61 | 177.8 | a_clip_goes_into_at_most_two_calls (14.0 s) |
| explainertest | .venv-tts | 115/115 | 212.9 | payoff_first_opens_on_the_payoff_on_real_frames (29.9 s) |
| selftest | .venv | 3/3 | 14.4 | 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s) (13.9 s) |
| **all** | | **1110** | **1102.3** | |

Slowest checks:

- 43.6 s editortest: end_to_end_a_v4_short_with_its_replay
- 42.1 s editortest: end_to_end_a_v4_short_names_its_payoff
- 29.9 s explainertest: payoff_first_opens_on_the_payoff_on_real_frames
- 19.4 s explainertest: look_render_has_no_black_screen
- 17.7 s editortest: the_render_fails_on_the_clean_voice_and_only_flags_the_mix
- 17.3 s editortest: a_short_whose_hook_is_misheard_fails_and_one_heard_right_is_ready
- 14.6 s explainertest: beats_render_lock_on_follows_the_zoom
- 14.0 s watchtest: a_clip_goes_into_at_most_two_calls
- 13.9 s selftest: 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s)
- 13.4 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
<!-- /full -->
