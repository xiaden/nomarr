"""Names vulture cannot see being used (run by tests/test_architecture_qc.py::test_no_dead_code).

Vulture reads every ``_.name`` below as a use of ``name``. Settings and the patterns that already cover
whole families (route handlers, validators, excluded schema modules) are in ``[tool.vulture]`` in
pyproject.toml; list a name here only when no pattern fits, with who uses it.
"""

from unittest.mock import Mock

_ = Mock()

# Called from scripts/ (research and build tooling, not scanned).
_.preprocess_for_backbone  # scripts/embedding_research/common/embed.py
_.pipeline_license  # scripts/tools/build_pipeline_models.py
_.mood_head_weights_license  # scripts/tools/extract_mood_head_weights.py
_.transport_scores  # scripts/segmentation_research/measure_transport.py
_.section_scores_many  # scripts/segmentation_research/listenbrainz_full_eval.py

# Read by modules the scan excludes (interfaces/api/types: Pydantic response models).
_.match_rate  # PlaylistImportResponse.from_dto
_.get_unmatched  # PlaylistImportResponse.from_dto
_.get_ambiguous  # PlaylistImportResponse.from_dto
_.TAG_MATRIX_MAX_AXIS_SPECS  # TagMatrixRequest max_length

# Type names used only inside string annotations or cast("...") calls.
_.Hashable  # TypeVar bound="Hashable" in genre_family_comp, compare_comp, duel_comp
_.CursorResult  # cast("CursorResult[Any]", ...) in calibration_repo
_.MoodName  # cast("list[MoodName]", ...) in mood_mix_if
_.RecoveryAction  # cast("RecoveryAction | None", ...) in work_status_comp
_.SelectedRunCounts  # cast("SelectedRunCounts", ...) in work_status_comp
_.WriteEvidenceClass  # cast(...) in work_status_comp
_.WriteOutcomeStatus  # cast(...) in work_status_comp
_.WriteRequestedMode  # cast(...) in work_status_comp

# Read by key only.
_.busy_percent  # VramTelemetry["busy_percent"] in pool_size_ops

# Callbacks and attributes read by libraries.
_.should_sample  # OpenTelemetry calls the sampler in helpers/telemetry
_.get_description  # OpenTelemetry calls the sampler in helpers/telemetry
_.on_any_event  # watchdog calls it on the file-system event handler
_.log_severity_level  # onnxruntime SessionOptions attribute
_.intra_op_num_threads  # onnxruntime SessionOptions attribute
_.inter_op_num_threads  # onnxruntime SessionOptions attribute
_.nomarr_identity_tag  # logging format string %(nomarr_identity_tag)s
_.nomarr_role_tag  # logging format string %(nomarr_role_tag)s
_.context_str  # logging format string %(context_str)s
_.model_config  # Pydantic model configuration in navidrome_v1_if

# Fields of Pydantic response models, TypedDicts and result dataclasses that reach the UI or the plugin
# through model_dump / asdict / JSON, never through attribute access in Python.
_.track_number  # Navidrome track descriptor (descriptor_match_comp, find_similar_tracks_wf, navidrome_v1_if)
_.disc_number  # Navidrome track descriptor
_.nomarr_file_key  # Navidrome track descriptor
_.track_count  # Navidrome playlist response (navidrome_v1_if)
_.expires_in  # login response (auth_if), UI api-schema
_.index_exists  # vector stats response (library_if)
_.seen_intros  # preferences document (facades/preferences, preferences_if)
_.open_layers  # preferences document
_.year_distribution  # collection overview result (collection_overview_comp)
_.genre_distribution  # collection overview result
_.estimated_kbps  # conversion plan response (format_conversion_if)
_.files_truncated  # conversion plan response
_.bytes_before  # conversion result (format_conversion_if, convert_library_format_wf)
_.clean_result  # conversion status response
_.wiki_state  # genre sound response (genre_sound_if)
_.often_with  # genre sound response
_.unchanged_songs  # genre sound response
_.changed_tags  # genre sound response
_.unchanged_tags  # genre sound response
_.added_song_tags  # tag curation response (tag_curation_if)
_.pending_files  # tag curation response
_.changed_on_disk  # tag curation response
_.is_nomarr  # tag curation response
_.completed_files  # apply-calibration progress dict (facades/tagging/config, apply_calibration_wf)
_.current_file  # apply-calibration progress dict
_.current_head  # histogram generation progress dict (facades/calibration)
_.current_head_index  # histogram generation progress dict
_.completed_heads  # histogram generation progress dict
_.remaining_heads  # histogram generation progress dict
_.last_updated  # histogram generation progress dict

# Fields of records built from database rows and read only by tests or by JSON export.
_.needs_tagging  # Song row mapper; asserted in tests/unit/helpers/dataclasses/test_song_dataclass.py
_.write_claimed_by  # Song row mapper; asserted in test_song_dataclass.py
_.calibration_state  # library pipeline-state defaults (library_domain_dataclasses)
_.old_path  # MoveMatch, asserted in test_move_detection_comp.py
_.old_duration  # MoveMatch, asserted in test_move_detection_comp.py
_.saved  # CleanResult, asserted in test_container_tags_comp.py
_.has_tagged_state  # StateTaggedSong, built in library_song_query_comp, set in tests
_.b2  # MoodHead dense_1 bias: loaded with its layer, cancels in the two-class contrast

# Dead in nomarr/ but kept: a test that cites a spec calls it (as the thing under test or as setup). Delete the
# test together with the code once its spec is retired.
_.add_calibration_history_snapshot  # kept, spec-citing tests call it: test_calibration_repo.py
_.add_folder  # kept, spec-citing tests call it: test_folder_repo.py
_.add_song  # kept, spec-citing tests call it: test_library_db.py
_.assign_tag_to_song  # kept, spec-citing tests call it: test_tag_repo.py
_.bootstrap_states  # kept, spec-citing tests call it: test_song_hydration_pg.py, test_song_hydration_repo.py
_.build_song_tag_assignments  # kept, spec-citing tests call it: test_entity_seeding_comp.py
_.build_track_descriptor  # kept, spec-citing tests call it: test_descriptor_match_comp.py
_.bulk_delete_songs  # kept, spec-citing tests call it: test_library_song_mutation_comp.py, test_process_file_wf.py
_.cleanup_completed_tasks  # kept, spec-citing tests call it: test_background_task_svc.py
_.count_sessions  # kept, spec-citing tests call it: test_app_repo.py
_.create_or_replace_playlist  # kept, spec-citing tests call it: test_subsonic_client_comp.py
_.delete_library_song  # kept, spec-citing tests call it: test_library_song_mutation_comp.py
_.delete_output_streams_for_song  # kept, spec-citing tests call it: test_output_repo.py
_.delete_state  # kept, spec-citing tests call it: test_calibration_repo.py
_.ensure_song_state  # kept, spec-citing tests call it: test_song_state_repo.py
_.export_calibration_state_to_json  # kept, spec-citing tests call it: test_ml_calibration_comp.py
_.find_nearest  # kept, spec-citing tests call it: test_vector_backbones_pg.py, test_vector_repo.py
_.get_album  # kept, spec-citing tests call it: test_subsonic_client_comp.py
_.get_album_list2  # kept, spec-citing tests call it: test_subsonic_client_comp.py
_.get_mood_balance  # kept, spec-citing tests call it: test_mood_analysis_comp.py
_.get_mood_coverage  # kept, spec-citing tests call it: test_mood_analysis_comp.py
_.get_playlists  # kept, spec-citing tests call it: test_subsonic_client_comp.py
_.get_sessions_expiring_before  # kept, spec-citing tests call it: test_app_repo.py
_.get_song_tag_edges_for_tags  # kept, spec-citing tests call it: test_tag_repo.py
_.get_tag_value_frequencies  # kept, spec-citing tests call it: test_tag_repo.py
_.get_tagged_file_paths  # kept, spec-citing tests call it: test_library_song_query_comp.py
_.get_values  # kept, spec-citing tests call it: test_tag_mapper.py, test_tags_dataclass.py
_.import_calibration_state_from_json  # kept, spec-citing tests call it: test_ml_calibration_comp.py
_.insert_embedding  # kept, spec-citing tests call it: test_vector_backbones_pg.py, test_vector_repo.py
_.is_deezer_url  # kept, spec-citing tests call it: test_url_parser_ssrf.py
_.is_library_scanning  # kept, spec-citing tests call it: test_scan_lifecycle_comp.py
_.list_claims  # kept, spec-citing tests call it: test_library_song_state_comp.py, test_next_song_in_state_pg.py
_.list_states_for_model  # kept, spec-citing tests call it: test_calibration_repo.py
_.list_tasks  # kept, spec-citing tests call it: test_background_task_svc.py
_.parse_tag_values  # kept, spec-citing tests call it: test_tag_extraction_worker.py
_.probabilities  # kept, spec-citing tests call it: test_ml_mood_subspace_comp.py
_.remove_state_for_songs  # kept, spec-citing tests call it: test_clean_nom_tags_pg.py
_.store_output_stream  # kept, spec-citing tests call it: test_output_repo.py
_.switch_watch_mode  # kept, spec-citing tests call it: test_file_watcher_svc.py
_.tags_from_tag_rows  # kept, spec-citing tests call it: test_tag_mapper.py
_.truncate_song_state_edges  # kept, spec-citing tests call it: conftest.py
_.update_scan  # kept, spec-citing tests call it: test_scan_repo.py
_.update_song  # kept, spec-citing tests call it: test_song_hydration_repo.py, test_song_repo.py
_.dequantise_column  # kept, spec-citing tests call it: test_library_map_codec_helper.py
