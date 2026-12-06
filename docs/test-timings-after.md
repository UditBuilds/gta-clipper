# Test timings after PR 31

Written by run_tests.py: each tier's part is replaced by its latest complete run. The seconds of a check that makes something other checks share (a render, a video) hold that too.

<!-- quick -->
## --quick: 671 checks in 3.6 min (Dec 06, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.4 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 75/75 | 17.8 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.3 s) |
| memetest | .venv | 70/70 | 44.1 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (13.1 s) |
| indextest | .venv | 50/50 | 3.6 | e2e_sheets_are_cut_at_the_right_times (1.4 s) |
| shorttest | .venv | 80/80 | 76.2 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (6.8 s) |
| calibtest | .venv | 37/37 | 14.2 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.6 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.5 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 7/7 | 0.5 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.3 s) |
| hudtest | .venv | 9/9 | 2.4 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 27/27 | 4.4 | a_finished_profile_is_never_written_again_by_hand_either (1.4 s) |
| launchtest | .venv-tts | 47/47 | 6.3 | subtitle_sheets_cut_the_band_at_full_size (1.5 s) |
| topictest | .venv-tts | 19/19 | 5.2 | a_full_screen_clip_has_its_inset_only_in_its_window (1.2 s) |
| editortest | .venv-tts | 73/73 | 15.3 | render_punches_in_on_the_payoffs_shot_and_holds_it_over_the_replay (2.2 s) |
| explainertest | .venv-tts | 67/67 | 25.0 | text_stays_in_the_safe_area (3.6 s) |
| **all** | | **671** | **217.8** | |

Slowest checks:

- 13.1 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 6.8 s shorttest: make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed
- 6.6 s calibtest: gta6_stars_on_real_frames_and_the_robbery_camera_icon
- 5.9 s shorttest: dec1_1_approved_seconds_let_the_index_s_cutscene_and_phone_labels_through_inside_them_only
- 5.7 s shorttest: dec1b_a_inside_approved_seconds_the_safety_question_s_phone_and_cutscene_answers_are_flags
- 5.6 s memetest: a_silent_a_humming_or_a_frozen_cut_is_not_a_live_start
- 5.0 s shorttest: dec1_a_the_payoff_shot_and_every_shot_of_the_last_line_are_up_a_whole_second
- 4.5 s memetest: a_full_bleed_render_has_its_caption_on_the_first_and_last_frames
- 4.3 s shorttest: make_short_checks_the_owners_gameplay_like_footage_short_and_records_it_unlocked
- 4.1 s shorttest: a_payoff_first_render_that_does_not_open_on_the_payoff_is_not_ready
<!-- /quick -->

<!-- full -->
## --full: 729 checks in 10.0 min (Dec 02, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 14/14 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.4 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 75/75 | 21.0 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.1 s) |
| memetest | .venv | 71/71 | 57.2 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (13.6 s) |
| indextest | .venv | 50/50 | 3.6 | e2e_sheets_are_cut_at_the_right_times (1.4 s) |
| shorttest | .venv | 79/79 | 78.3 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (7.3 s) |
| calibtest | .venv | 40/40 | 30.4 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.8 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| importtest | .venv | 11/11 | 0.5 | r2_5_a_file_still_being_written_is_never_copied_and_one_that_fails_is_listed (0.2 s) |
| backuptest | .venv | 7/7 | 0.5 | it_keeps_the_14_newest_and_the_last_good_copy_and_touches_nothing_else (0.3 s) |
| hudtest | .venv | 9/9 | 2.4 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 32/32 | 18.3 | bars_are_found_with_no_hint_and_the_hud_on_under_half_the_time (8.6 s) |
| launchtest | .venv-tts | 47/47 | 7.1 | subtitle_sheets_cut_the_band_at_full_size (1.9 s) |
| topictest | .venv-tts | 21/21 | 16.4 | hud6_reads_a_made_up_recording_and_finds_the_changes (5.7 s) |
| editortest | .venv-tts | 83/83 | 154.0 | end_to_end_a_v4_short_with_its_replay (43.6 s) |
| explainertest | .venv-tts | 102/102 | 192.2 | payoff_first_opens_on_the_payoff_on_real_frames (27.4 s) |
| selftest | .venv | 3/3 | 14.5 | 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s) (13.9 s) |
| **all** | | **729** | **598.7** | |

Slowest checks:

- 43.6 s editortest: end_to_end_a_v4_short_with_its_replay
- 42.1 s editortest: end_to_end_a_v4_short_names_its_payoff
- 27.4 s explainertest: payoff_first_opens_on_the_payoff_on_real_frames
- 19.8 s explainertest: look_render_has_no_black_screen
- 18.5 s editortest: a_short_whose_hook_is_misheard_fails_and_one_heard_right_is_ready
- 18.4 s editortest: the_render_fails_on_the_clean_voice_and_only_flags_the_mix
- 15.6 s explainertest: beats_render_lock_on_follows_the_zoom
- 13.9 s selftest: 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s)
- 13.6 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 11.4 s explainertest: banner_and_pill_stay_in_the_safe_area
<!-- /full -->
