"""Host-backed device observations and project-level device identities."""

from dataclasses import dataclass
from datetime import datetime, timezone
from time import monotonic

from uff_host.api import DeviceError, Endpoint, Rejected, query, resource_lock
from uff_host.protocol import ProtocolError
from uff_release import Deployment

IDENTITY_FIELDS = ("vendor_id", "product_id", "component_id")
FRESH_SECONDS = 30


@dataclass(frozen=True)
class Observation:
    target: str
    phase: str
    at: str
    measured: float
    data: dict
    error: str = ""

    def state(self, now=None):
        now = monotonic() if now is None else now
        return "device_stale" if self.phase == "device_online" and now - self.measured > FRESH_SECONDS else self.phase


def conflicting_targets(station):
    routes = {}
    for name, endpoint in station.endpoints.items():
        base = endpoint.resource()
        keys = ({(base, endpoint.options[key]) for key in ("rx", "tx")}
                if endpoint.kind == "can" else {base})
        for key in keys:
            routes.setdefault(key, set()).add(name)
    return {name for targets in routes.values() if len(targets) > 1 for name in targets}


def inspect_target(station, target):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stamp = monotonic()
    if target in conflicting_targets(station):
        return Observation(target, "device_conflict", now, stamp, {}, "DEVICE_ENDPOINT_CONFLICT")
    expected = Deployment.load(station.policy).targets.get(target)
    try:
        with station.session(target) as client:
            observed = query(client)
            observed["device_uid"] = client.device_uid()
            verified = expected is not None and all(
                observed["identity"][key] == expected[key] for key in IDENTITY_FIELDS
            )
            bound = station.endpoints[target].options.get("expected_uid")
            if bound is not None:
                verified = verified and bound == observed["device_uid"]
            state = observed["status"]
            running = client.query_image() if state.get("confirmed_manifest_digest") else None
            slots = []
            for role in ("PRIMARY", "SECONDARY", "RECOVERY", "SCRATCH"):
                try:
                    slots.append(client.slot_info(role))
                except DeviceError:
                    # Layout and role availability are reported by each device.
                    continue
    except Rejected as exc:
        if str(exc) != "BUSY":
            raise
        return Observation(target, "device_busy", now, stamp, {}, "BUSY")
    except (OSError, EOFError, ProtocolError, DeviceError) as exc:
        return Observation(target, "device_offline", now, stamp, {}, type(exc).__name__)
    return Observation(target, "device_online" if verified else "device_conflict", now, stamp,
                       {**observed, "running_image": running, "slots": slots},
                       "" if verified else "DEVICE_IDENTITY_MISMATCH")


def scan(station, targets):
    return tuple(inspect_target(station, target) for target in targets)


def serial_ports():
    from serial.tools.list_ports import comports

    return [port.device for port in comports()]


def inspect_serial(address, baud):
    endpoint = Endpoint("serial", address, {"baud": baud})
    with resource_lock(endpoint.resource()), endpoint.connect() as client:
        return query(client)
