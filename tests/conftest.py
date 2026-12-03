import os
from pathlib import Path
import pytest

from uff_host.api import Station
from uff_studio.demo import create
from uff_studio.service import Services
from uff_studio.workspace import Workspace


@pytest.fixture
def bench(tmp_path):
    root = create(tmp_path / "bench")
    station = Station(root / "station.json", os.environ.get("UFF_NATIVE_TEST_BINARY"))
    return root, Services(Workspace(root / "workspace"), station)


@pytest.fixture
def native(bench):
    root, services = bench
    if not services.station.native or not Path(services.station.native).is_file():
        pytest.skip("Set UFF_NATIVE_TEST_BINARY to the built Core uff_native")
    return root, services


def artifact(services, name):
    return next(a["digest"] for a in services.ws.artifacts() if a["name"] == name)
