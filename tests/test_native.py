import json
from pathlib import Path
from unittest.mock import patch

import pytest
from uff_host.api import Rejected, Station
from uff_studio.service import Services
from uff_studio.workspace import Workspace
from conftest import artifact


@pytest.mark.parametrize("strategy", ["direct", "copy", "swap", "xip"])
def test_confirmed_means_readback_after_restart(native, strategy):
    root, s = native
    endpoint = s.station.endpoints["power"]
    endpoint.options["strategy"] = strategy
    digest = artifact(s, "power.ufi")
    preview = s.preview("power", digest)
    if strategy == "direct":
        with pytest.raises(Rejected, match="DIRECT"):
            s.run("power", digest, binding=True, expected=preview)
        assert s.ws.jobs() == []
    result = s.run("power", digest, binding=True, direct=strategy == "direct", expected=preview)
    assert result["state"] == "success"
    with s.station.session("power") as client:
        assert client.status()["phase"] == "IDLE"
        assert client.query_image()["payload_digest"] == preview["image"]["payload_digest"]
        assert client.last_result() == {"result": "CONFIRMED", "transaction": 1}
    types = [e["kind"] for e in s.ws.events(result["id"])]
    assert "frame" in types and "reboot_intent" in types and types[-1] == "success"


def test_pause_restart_and_explicit_abort(native):
    root, s = native
    digest = artifact(s, "power.ufi")
    count = 0

    def pause():
        nonlocal count
        count += 1
        return count > 5

    result = s.run("power", digest, binding=True, pause=pause)
    assert result["state"] == "paused"
    with s.station.session("power") as client:
        assert 0 < client.status()["committed"] < client.status()["total"]
    s = Services(Workspace(root / "workspace"), Station(root / "station.json", s.station.native))
    with pytest.raises(Rejected, match="BINDING"):
        s.run("power", digest, resume=result["id"], binding=False)
    assert s.run("power", digest, resume=result["id"], binding=True)["state"] == "success"
    other = artifact(s, "chassis.ufi")
    result = s.run("chassis", other, binding=True, pause=lambda: True)
    assert s.run("chassis", other, resume=result["id"], binding=True, operation="abort")["state"] == "aborted"


def test_never_counts_trial_as_success_or_reset_twice(native):
    _, s = native
    s.station.endpoints["power"].options["self_test"] = "manual"
    digest = artifact(s, "power.ufi")
    row = s.run("power", digest, binding=True)
    assert row["state"] == "waiting"
    retry = s.run("power", digest, binding=True, resume=row["id"])
    # A process restart may consume a local trial, even without a remote REBOOT.
    assert retry["state"] != "success"
    assert sum(e["kind"] == "reboot_intent" for e in s.ws.events(row["id"])) == 1


def test_uncertain_reset_ack_is_reconciled(native):
    from uff_host.update import Client

    _, s = native
    original = Client.reboot

    def lost_ack(client, tid):
        original(client, tid)
        raise EOFError("lost response")

    with patch.object(Client, "reboot", lost_ack):
        row = s.run("power", artifact(s, "power.ufi"), binding=True)
    assert row["state"] == "success"  # independent RESULT and IMAGE still readable


def test_policy_identity_and_changed_artifact_fail_before_begin(native):
    root, s = native
    digest = artifact(s, "power.ufi")
    with pytest.raises((ValueError, Rejected)):
        s.run("chassis", digest, binding=True)
    preview = s.preview("power", digest)
    endpoint = s.station.endpoints["power"]
    endpoint.options["hardware"] = 7
    with pytest.raises(Rejected, match="BINDING"):
        s.run("power", digest, expected=preview, binding=True)
    endpoint.options["hardware"] = 1
    policy = json.loads((root / "policy.json").read_text())
    policy["targets"]["power"]["keys"]["1"]["revoked"] = True
    (root / "policy.json").write_text(json.dumps(policy))
    with pytest.raises(ValueError, match="revoked"):
        s.run("power", digest, binding=True)
    s.ws.path(digest).write_bytes(b"changed")
    with pytest.raises(Rejected, match="DIGEST"):
        s.run("power", digest, binding=True)
    assert not s.ws.jobs()
    with s.station.session("power") as client:
        assert client.status()["transaction"] == 0


def test_fleet_order_final_readback_and_workspace_switch(native):
    root, s = native
    digest = artifact(s, "bench.ufr")
    assert s.fleet(digest, True)
    journal = json.loads(s.station.journal.read_text())
    assert journal["phase"] == "COMPLETE" and set(journal["nodes"]) == {"power", "chassis"}
    job = s.ws.jobs()[0]
    assert json.loads(job["plan"])["order"] == ["power", "chassis"]
    events = s.ws.events(job["id"])
    stages = [json.loads(e["data"])["nodes"] for e in events if e["kind"] == "fleet_checkpoint"]
    assert all(st["power"]["stage"] == "CONFIRMED" for st in stages if st["chassis"]["stage"] == "ACTIVATING")
    assert any(all(x["stage"] == "PREPARED" for x in st.values()) for st in stages)
    second = Services(Workspace(root / "ws2"), s.station)
    second.import_artifact(root / "bench.ufr")
    assert second.fleet(digest, True)
    # The original station journal remains authoritative. Hardware drift is visible.
    Path(s.station.endpoints["chassis"].address).unlink()
    with pytest.raises(Rejected, match="CONFIRMATION"):
        second.fleet(digest, True)


def test_fleet_holds_on_direct_and_excludes_single_writes(native):
    root, s = native
    s.station.endpoints["power"].options["strategy"] = "direct"
    with pytest.raises(ValueError, match="safely prepare"):
        s.fleet(artifact(s, "bench.ufr"), True)
    assert (root / "native.hold").exists()
    assert json.loads(s.station.journal.read_text())["phase"] == "HELD"
    with pytest.raises(Rejected, match="FLEET_HELD"):
        s.run("chassis", artifact(s, "chassis.ufi"), binding=True)


def test_imported_policy_cannot_execute_connectors(native):
    root, s = native
    site = root / "policy.json"
    marker = root / "unexpected"
    import sys

    command = [sys.executable, "-c", f"open({str(marker)!r},'w').close()"]
    data = json.loads(site.read_text())
    data["interlock"] = command
    data["targets"]["power"]["connection"] = {"command": command}
    site.write_text(json.dumps(data))
    assert s.fleet(artifact(s, "bench.ufr"), True) and not marker.exists()


def test_real_process_exit_recovers_same_intent(native):
    import os
    import subprocess
    import sys

    root, s = native
    digest = artifact(s, "power.ufi")
    program = """
import os,sys
from uff_host.jobs import DeploymentService
from uff_host.runtime import RuntimeStore
from uff_host.api import Station
from pathlib import Path
root=Path(sys.argv[1])
service=DeploymentService(RuntimeStore(root/'workspace'),Station(root/'station.json',sys.argv[2]))
def cut(kind,data):
    if kind=='progress':
        os._exit(72)
service.run('power',sys.argv[3],binding=True,notify=cut)
"""
    child = subprocess.run([sys.executable, "-c", program, str(root), s.station.native, digest], timeout=20)
    assert child.returncode == 72
    ws = Workspace(root / "workspace")
    job = ws.jobs()[0]
    assert job["state"] == "interrupted"
    before = json.loads(job["plan"])
    result = Services(ws, s.station).run("power", digest, binding=True, resume=job["id"])
    assert result["state"] == "success" and json.loads(result["plan"])["transaction"] == before["transaction"]
    batch = ws.read_events(job["id"])
    assert [ev.sequence for ev in batch] == list(range(1, len(batch) + 1))
    assert ws.read_events(job["id"], batch[-1].sequence) == []


@pytest.mark.skipif(__import__("os").name != "posix", reason="POSIX PTY fixture")
def test_pyserial_pty_queries_and_upgrades_native(native):
    import os
    import subprocess
    import tty
    from uff_host.api import Endpoint

    root, s = native
    master, slave = os.openpty()
    tty.setraw(slave)
    try:
        argv = [
            s.station.native,
            "--flash",
            str(root / "serial.nor"),
            "--public-key",
            str(root / "image.sec1"),
            "--maintenance",
            "--strategy",
            "copy",
            "--self-test",
            "pass",
        ]
        proc = subprocess.Popen(argv, stdin=master, stdout=master)
        try:
            s.station.endpoints["power"] = Endpoint("serial", os.ttyname(slave), {"baud": 115200})
            digest = artifact(s, "power.ufi")
            assert s.preview("power", digest)["identity"]["product_id"] == 1
            assert s.run("power", digest, binding=True)["state"] == "success"
        finally:
            proc.terminate()
            proc.wait(timeout=5)
    finally:
        os.close(master)
        os.close(slave)


def test_managed_pty_run_reopens_original_uid_and_verified_image(native):
    """Exercise the Studio/Host public boundary on a serial link to the software peer."""
    import os
    import subprocess
    import tty
    from contextlib import ExitStack
    from uff_host.api import Station
    from uff_host.deployment.models import RunState
    from uff_studio.runtime.dispatch import DispatchContext, DispatchSession

    root, services = native
    uid = "power-fixture"
    station_file = root / "pty-station.json"
    config = json.loads(services.station.config_path.read_text())
    digest = artifact(services, "power.ufi")
    with ExitStack() as cleanup:
        master, slave = os.openpty()
        cleanup.callback(os.close, master)
        cleanup.callback(os.close, slave)
        tty.setraw(slave)
        config["endpoints"] = {"power": dict(kind="serial", address=os.ttyname(slave),
                                              options=dict(expected_uid=uid.encode().hex(), qualification="pty"))}
        station_file.write_text(json.dumps(config))
        peer = subprocess.Popen([services.station.native, "--flash", str(root / "managed.nor"),
                                 "--public-key", str(root / "image.sec1"), "--maintenance", "--self-test",
                                 "pass", "--fixture-uid", uid], stdin=master, stdout=master)
        cleanup.callback(peer.wait, 5)
        cleanup.callback(peer.terminate)
        context = DispatchContext.from_station(services.ws, Station(station_file))
        assert context.transport == "serial"
        plan = context.api().create_plan("independent", {"power": digest})
        assert plan.jobs[0].device_id == "uid/" + uid.encode().hex()
        frame = DispatchSession(context).run(lambda *_: None, plan=plan, operator="fixture")
        assert frame.state == RunState.COMPLETED and frame.confirmed == {"power"}
        reopened = DispatchContext.from_station(services.ws, Station(station_file))
        restored = DispatchSession.frame(reopened, frame.run_id)
        assert restored.confirmed == {"power"} and restored.plan.digest == plan.digest
        assert reopened.monitor().device_job(frame.run_id, "power").transaction == 1
