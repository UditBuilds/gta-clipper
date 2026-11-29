# Test timings after PR 31

Written by run_tests.py: each tier's part is replaced by its latest complete run. The seconds of a check that makes something other checks share (a render, a video) hold that too.

<!-- quick -->
## --quick: 599 checks in 2.6 min (Nov 29, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 12/12 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.3 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.0 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 73/73 | 16.7 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.0 s) |
| memetest | .venv | 54/54 | 39.6 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (12.9 s) |
| indextest | .venv | 50/50 | 3.4 | e2e_sheets_are_cut_at_the_right_times (1.2 s) |
| shorttest | .venv | 49/49 | 21.5 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (6.8 s) |
| calibtest | .venv | 37/37 | 14.2 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.6 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| hudtest | .venv | 9/9 | 2.4 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 27/27 | 4.2 | a_finished_profile_is_never_written_again_by_hand_either (1.3 s) |
| launchtest | .venv-tts | 47/47 | 6.3 | subtitle_sheets_cut_the_band_at_full_size (1.5 s) |
| topictest | .venv-tts | 19/19 | 5.1 | a_full_screen_clip_has_its_inset_only_in_its_window (1.2 s) |
| storytest | .venv-tts | 7/7 | 0.2 | a_story_short_that_keeps_the_rules_passes (0.1 s) |
| editortest | .venv-tts | 71/71 | 15.0 | render_punches_in_on_the_payoffs_shot_and_holds_it_over_the_replay (2.1 s) |
| explainertest | .venv-tts | 59/59 | 27.0 | text_stays_in_the_safe_area (3.6 s) |
| **all** | | **599** | **157.9** | |

Slowest checks:

- 12.9 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 6.8 s shorttest: make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed
- 6.6 s calibtest: gta6_stars_on_real_frames_and_the_robbery_camera_icon
- 5.6 s memetest: a_silent_a_humming_or_a_frozen_cut_is_not_a_live_start
- 4.4 s memetest: a_full_bleed_render_has_its_caption_on_the_first_and_last_frames
- 4.3 s shorttest: make_short_checks_the_owners_gameplay_like_footage_short_and_records_it_unlocked
- 3.7 s memetest: a_length_that_is_not_whole_frames_keeps_every_frame
- 3.7 s memetest: a_letterbox_render_keeps_black_bars_and_the_caption_in_the_top_bar
- 3.6 s memetest: a_punch_in_zooms_toward_the_subject_by_its_factor
- 3.6 s explainertest: text_stays_in_the_safe_area
<!-- /quick -->

<!-- full -->
## --full: 657 checks in 7.9 min (Nov 29, 2026)

| suite | interpreter | checks | seconds | slowest check |
|---|---|---:|---:|---|
| runnertest | .venv | 12/12 | 0.7 | a_check_that_returns_a_tuple_can_fail (0.3 s) |
| evaltest | .venv | 21/21 | 0.1 | touch_at_clip_end_is_not_a_hit (0.1 s) |
| spreadtest | .venv | 8/8 | 0.2 | short_wall_splits_v9_not_v10 (0.1 s) |
| vlmtest | .venv | 39/39 | 0.6 | stars_options_stop_clip_py_at_once (0.5 s) |
| varietytest | .venv | 14/14 | 0.6 | repick_runs_on_cached_data_and_leaves_the_run_alone (0.4 s) |
| banktest | .venv | 73/73 | 16.3 | prepare_picks_from_the_bank_and_needs_no_new_recording (2.0 s) |
| memetest | .venv | 55/55 | 48.2 | a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4 (12.9 s) |
| indextest | .venv | 50/50 | 3.4 | e2e_sheets_are_cut_at_the_right_times (1.2 s) |
| shorttest | .venv | 49/49 | 21.0 | make_short_asks_the_safety_question_and_whisper_about_gameplay_and_fails_closed (6.7 s) |
| calibtest | .venv | 40/40 | 28.8 | gta6_stars_on_real_frames_and_the_robbery_camera_icon (6.5 s) |
| hooktest | .venv | 3/3 | 0.2 | a_normal_clip_run_still_needs_a_video (0.1 s) |
| hudtest | .venv | 9/9 | 2.4 | test1 3 (0.5 s) |
| footagetest | .venv-tts | 32/32 | 17.5 | bars_are_found_with_no_hint_and_the_hud_on_under_half_the_time (8.9 s) |
| launchtest | .venv-tts | 47/47 | 6.4 | subtitle_sheets_cut_the_band_at_full_size (1.5 s) |
| topictest | .venv-tts | 21/21 | 15.8 | hud6_reads_a_made_up_recording_and_finds_the_changes (5.8 s) |
| storytest | .venv-tts | 7/7 | 0.2 | a_story_short_that_keeps_the_rules_passes (0.1 s) |
| editortest | .venv-tts | 81/81 | 140.6 | end_to_end_a_v4_short_with_its_replay (40.0 s) |
| explainertest | .venv-tts | 93/93 | 155.2 | look_render_has_no_black_screen (17.9 s) |
| selftest | .venv | 3/3 | 14.2 | 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s) (13.7 s) |
| **all** | | **657** | **472.4** | |

Slowest checks:

- 40.0 s editortest: end_to_end_a_v4_short_with_its_replay
- 38.4 s editortest: end_to_end_a_v4_short_names_its_payoff
- 17.9 s explainertest: look_render_has_no_black_screen
- 16.4 s editortest: a_short_whose_hook_is_misheard_fails_and_one_heard_right_is_ready
- 16.4 s editortest: the_render_fails_on_the_clean_voice_and_only_flags_the_mix
- 13.8 s explainertest: beats_render_lock_on_follows_the_zoom
- 13.7 s selftest: 40.0 s -> clip 1 34.80-49.80 s, peak 40.00 s (off by +0.00 s)
- 12.9 s memetest: a_render_that_fails_a_check_on_the_finished_file_leaves_no_short_mp4
- 11.0 s explainertest: banner_and_pill_stay_in_the_safe_area
- 10.0 s explainertest: beats_render_video_backgrounds_and_cards
<!-- /full -->
