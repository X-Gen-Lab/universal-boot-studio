"""Named Studio entry points to the Host's legacy deployment service."""

from uff_host.jobs import DeploymentService


class HostGateway:
    def __init__(self, workspace, station):
        self.service = DeploymentService(workspace.runtime, station)

    def require_station(self):
        return self.service.require_station()

    def preview(self, target, digest):
        return self.service.preview(target, digest)

    def run(self, target, digest, **options):
        return self.service.run(target, digest, **options)

    def fleet(self, digest, binding, notify=lambda *_: None):
        return self.service.fleet(digest, binding, notify)
