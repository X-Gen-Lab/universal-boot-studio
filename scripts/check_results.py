"""CI requires actual passing executions for the platform's declared scope."""
import sys
from xml.etree import ElementTree

cases = ElementTree.parse(sys.argv[1]).findall(".//testcase")
names = {case.get("name") for case in cases}
required = {"test_station_tcp_device_observations", "test_live_language_worker_and_restore",
            "test_provider_verifies_before_publication", "test_concurrent_import_and_crash_recovery"}
required.update({"test_compare_payload_differences_and_signed_metadata",
                 "test_firmware_inventory_filter_and_compare_dialog", "test_static_ui_keys_have_unique_translations",
                 "test_queued_reads_preserve_order_and_run_after_errors",
                 "test_project_switch_isolates_artifacts_station_and_intent"})
required.update({
    "test_deployment_center_filters_projects_and_localizes_resource_wait",
    "test_observation_freshness_and_overlapping_can_routes",
    "test_source_catalog_verifies_snapshot_and_keeps_kinds",
    "test_diagnostics_page_uses_bounded_cursor_over_large_journal",
    "test_managed_diagnostics_scope_isolated",
    "test_production_recipe_checks_fixture_and_unique_scans",
    "test_deployment_review_requires_final_approval_and_operator",
    "test_candidate_release_binds_offline_assets_to_source_and_sdk_lock",
    "test_builder_pins_template_and_topology_routes_to_registered_target",
    "test_project_profiles_are_versioned_isolated_and_trace_exact_build",
    "test_product_release_preserves_constraints_and_expires_device_comparison",
    "test_site_authority_disables_legacy_write_controls",
    "test_application_context_discards_a_to_b_to_a_callback_and_clears_station",
    "test_independent_queries_and_compute_complete_during_a_deployment_lane",
    "test_background_failure_does_not_leak_after_project_switch",
    "test_projection_gap_replays_authoritative_snapshot_without_partial_delta",
    "test_task_table_keeps_persistent_selection_during_updates_and_reordering",
})
if sys.platform != "win32":
    required.update({"test_managed_pty_run_reopens_original_uid_and_verified_image",
                     "test_deployment_center_native_unified_single_creates_one_managed_run",
                     "test_native_production_batch_links_labels_to_verified_targets",
                     "test_deployment_center_native_runs_reopens_and_exports",
                     "test_deployment_center_native_pauses_and_resumes_same_run"})
    required.update({"test_gui_update_preflight_and_confirmation", "test_real_process_exit_recovers_same_intent",
                     "test_pyserial_pty_queries_and_upgrades_native"})
    required.update(f"test_confirmed_means_readback_after_restart[{s}]" for s in ("direct","copy","swap","xip"))
if missing := required - names:
    raise SystemExit(f"Missing mandatory tests: {sorted(missing)}")
if any(case.find(tag) is not None for case in cases for tag in ("skipped","error","failure")):
    raise SystemExit("A mandatory test did not pass")
print(f"{sys.platform}: {len(cases)} mandatory tests passed")
