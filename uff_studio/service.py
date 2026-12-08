"""The application service boundary shared by Qt and the headless workbench."""

from .infrastructure.host_gateway import HostGateway
from .infrastructure.tools_gateway import ToolsGateway


class Services:
    def __init__(self, workspace, station=None):
        self.ws, self.station = workspace, station
        self.host = HostGateway(workspace, station)
        self.tools = ToolsGateway(workspace, self.host)

        # Keep the original headless entry points bound to this context.
        self.require_station = self.host.require_station
        self.preview = self.host.preview
        self.run = self.host.run
        self.fleet = self.host.fleet
        self.build = self.tools.build
        self.build_source = self.tools.build_source
        self.import_artifact = self.tools.import_artifact
        self.inspect = self.tools.inspect
        self.firmware_details = self.tools.firmware_details
        self.release = self.tools.release
        self.compose = self.tools.compose
        self.compare_images = self.tools.compare_images
