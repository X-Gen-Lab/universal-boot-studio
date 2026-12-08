"""Project and station lifetime for application commands and background results."""

from copy import copy
from dataclasses import dataclass, replace

from uff_host.api import Station

from ..projects import Projects
from ..runtime.dispatch import DispatchContext
from ..service import Services
from ..workspace import Workspace


@dataclass(frozen=True, slots=True)
class ApplicationContext:
    projects: Projects
    project_id: str
    services: Services
    native: object
    generation: int = 0

    @property
    def workspace(self):
        return self.services.ws

    @property
    def station(self):
        return self.services.station


class ApplicationController:
    """Replace the active context atomically; in-flight operations keep their capture."""

    def __init__(self, workspace, station=None, native=None, binding=None):
        projects = Projects(workspace)
        project_id = projects.last()
        services = Services(projects.open(project_id), station)
        self._binding = binding
        self._binding_station = station.config_path if station else None
        self._binding_workspace = services.ws.root
        self.current = ApplicationContext(projects, project_id, services, native)

    def capture(self, callback):
        context = self.current

        def deliver(*args):
            if self.current is context:
                return callback(*args)
        return deliver

    def activate(self, projects, project_id):
        workspace = projects.open(project_id)
        projects.remember(project_id)
        self.current = ApplicationContext(projects, project_id, Services(workspace),
                                          self.current.native, self.current.generation + 1)

    def open_workspace(self, path):
        projects = Projects(Workspace(path))
        self.activate(projects, projects.last())

    def open_station(self, path):
        station = Station(path, self.current.native)
        station.interlock = None  # A station loaded through the desktop cannot register executables.
        self._set_station(station, self.current.native)

    def set_native(self, native):
        station = copy(self.current.station)
        if station is not None:
            station.native = native
        self._set_station(station, native)

    def _set_station(self, station, native):
        old = self.current
        self.current = replace(old, services=Services(old.workspace, station), native=native,
                               generation=old.generation + 1)

    def dispatch(self):
        context = self.current
        station = context.station
        binding = self._binding if station and station.config_path == self._binding_station else None
        if binding and context.workspace.root != self._binding_workspace:
            binding = (*binding[:3], None)
        return DispatchContext.from_station(context.workspace, station, binding)


@dataclass(slots=True)
class ProjectInventory:
    artifacts: list
    sources: list
    jobs: list
    pending: list
    profiles: tuple = ()

    @classmethod
    def read(cls, workspace):
        import json

        records = [dict(row, job=row["id"], target=json.loads(row["plan"])["target"]) for row in workspace.jobs()]
        closed = {"success", "failed", "aborted", "rolled_back", "recovery"}
        return cls(workspace.artifacts(), workspace.sources(), records,
                   [row for row in records if row["state"] not in closed], tuple(workspace.engineering.profiles()))
