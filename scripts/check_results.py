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
required.add("test_deployment_center_filters_projects_and_localizes_resource_wait")
if sys.platform != "win32":
    required.update({"test_deployment_center_native_runs_reopens_and_exports",
                     "test_deployment_center_native_pauses_and_resumes_same_run"})
    required.update({"test_gui_update_preflight_and_confirmation", "test_real_process_exit_recovers_same_intent",
                     "test_pyserial_pty_queries_and_upgrades_native"})
    required.update(f"test_confirmed_means_readback_after_restart[{s}]" for s in ("direct","copy","swap","xip"))
if missing := required - names:
    raise SystemExit(f"Missing mandatory tests: {sorted(missing)}")
if any(case.find(tag) is not None for case in cases for tag in ("skipped","error","failure")):
    raise SystemExit("A mandatory test did not pass")
print(f"{sys.platform}: {len(cases)} mandatory tests passed")
