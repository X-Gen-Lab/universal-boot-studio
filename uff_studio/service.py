"""Operator workflows used by Studio and by headless qualification tests."""

import json
from pathlib import Path
import tempfile

from uff_host.api import Rejected
from uff_tools.api import (
    ImageRequest,
    build_image,
    build_release,
    inspect_image,
    verify_image,
    verify_release,
)


from uff_host.jobs import DeploymentService


class Services(DeploymentService):
    def build(self, source, key, request: ImageRequest, capacity):
        if Path(key).resolve().is_relative_to(self.ws.root):
            raise Rejected("PRIVATE_LOCATION")
        with tempfile.TemporaryDirectory(dir=self.ws.meta) as tmp:
            out = Path(tmp) / (Path(source).stem + ".ufi")
            build_image(source, out, key, request, capacity=capacity)
            return self.ws.import_file(out)

    def import_artifact(self, path):
        return self.ws.import_file(
            path, validate_release=lambda p: verify_release(p, self.require_station().policy)
        )

    def release(self, spec, key_id, key):
        if Path(key).resolve().is_relative_to(self.ws.root):
            raise Rejected("PRIVATE_LOCATION")
        with tempfile.TemporaryDirectory(dir=self.ws.meta) as tmp:
            out = Path(tmp) / (Path(spec).stem + ".ufr")
            build_release(spec, self.require_station().policy, key_id, key, out)
            return self.import_artifact(out)

    def inspect(self, digest, kind, public=None):
        with self.ws.snapshot(digest, kind) as path:
            if kind == "ufr":
                return verify_release(path, self.require_station().policy)
            if public:
                with Path(public).open("rb") as f:
                    return dict(verification="signature_valid", **verify_image(path, f.read(66)))
            return dict(verification="format_valid", **inspect_image(path))

    def compose(self, config, key_id, key):
        from contextlib import ExitStack

        with tempfile.TemporaryDirectory(dir=self.ws.meta) as tmp, ExitStack() as sources:
            members = []
            for item in config["components"]:
                digest = item["digest"]
                source = sources.enter_context(self.ws.snapshot(digest))
                members.append(
                    dict(
                        name=item["name"],
                        requires=item["requires"],
                        encoding=item["encoding"],
                        image=str(source),
                    )
                )
            source = Path(tmp) / "release.json"
            source.write_text(json.dumps(dict(config, components=members)), encoding="utf-8")
            return self.release(source, key_id, key)
