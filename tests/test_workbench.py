from types import SimpleNamespace

from uff_host.api import Endpoint
from uff_studio.application.devices import Observation, conflicting_targets


def test_observation_freshness_and_overlapping_can_routes():
    sample = Observation("power", "device_online", "", 10, {})
    assert sample.state(40) == "device_online"
    assert sample.state(41) == "device_stale"
    station = SimpleNamespace(endpoints={
        "power": Endpoint("can", "can0", {"tx": 12, "rx": 13}),
        "chassis": Endpoint("can", "can0", {"tx": 14, "rx": 13}),
        "sensor": Endpoint("can", "can0", {"tx": 15, "rx": 16}),
        "lift": Endpoint("can", "can1", {"tx": 12, "rx": 13}),
    })
    assert conflicting_targets(station) == {"power", "chassis"}
