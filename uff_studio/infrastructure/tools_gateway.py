"""Artifact workflows backed by the Tools SDK and content-addressed snapshots."""

import json
from pathlib import Path
import tempfile

from uff_host.api import Rejected

from ..application.profiles import board_parameters
from dataclasses import asdict
from ..files import copy_atomic, write_atomic
from uff_tools.api import (
    ImageRequest,
    build_traced_image,
    validate_signing_input,
    build_release,
    inspect_image,
    verify_image,
    verify_release,
)


class ToolsGateway:
    def __init__(self, workspace, host):
        self.ws, self.host = workspace, host

    def _policy(self):
        return self.host.require_station().policy

    def build(self, source, key, request: ImageRequest, capacity, *, board=None):
        if Path(key).resolve().is_relative_to(self.ws.catalog_root):
            raise Rejected("PRIVATE_LOCATION")
        if Path(source).resolve() == Path(key).resolve() or Path(source).samefile(key):
            raise Rejected("PRIVATE_LOCATION")
        validate_signing_input(source, key)
        digest = self.ws.import_source(source)
        descriptor = {"digest": digest, "kind": Path(source).suffix.lower().lstrip(".")}
        return self.build_source(descriptor, key, request, capacity, board=board)

    def build_source(self, source, key, request, capacity, *, board=None):
        if Path(key).resolve().is_relative_to(self.ws.catalog_root):
            raise Rejected("PRIVATE_LOCATION")
        if board:
            expected = board_parameters(self.ws.engineering.document(board))
            actual = {**asdict(request), "capacity": capacity}
            if any(actual[k] != v for k, v in expected.items()):
                raise Rejected("PROFILE_PARAMETERS")
        with self.ws.source_snapshot(source["digest"], source["kind"]) as path, tempfile.TemporaryDirectory(
                dir=self.ws.meta) as tmp:
            out = Path(tmp) / (path.stem + ".ufi")
            record = build_traced_image(path, out, key, request, capacity=capacity)
            if record["source_digest"] != source["digest"]:
                raise Rejected("DIGEST")
            self.ws.engineering.record(record, board)
            return self.ws.import_file(out)

    def firmware_details(self, digest, public=None):
        with self.ws.snapshot(digest) as path:
            if public:
                with Path(public).open("rb") as stream:
                    manifest = verify_image(path, stream.read(66))
                verification = "signature_valid"
            else:
                manifest = inspect_image(path)
                verification = "format_valid"
            with path.open("rb") as stream:
                stream.seek(manifest["envelope_size"])
                payload = stream.read(256)
        return {"verification": verification, **manifest, "build_records": self.ws.engineering.builds(digest),
                "payload_preview": "\n".join(f"{i:08x}  {payload[i:i + 16].hex(' ')}"
                                             for i in range(0, len(payload), 16))}

    def import_artifact(self, path):
        return self.ws.import_file(
            path, validate_release=lambda p: verify_release(p, self._policy())
        )

    def release(self, spec, key_id, key):
        if Path(key).resolve().is_relative_to(self.ws.catalog_root):
            raise Rejected("PRIVATE_LOCATION")
        with tempfile.TemporaryDirectory(dir=self.ws.meta) as tmp:
            out = Path(tmp) / (Path(spec).stem + ".ufr")
            build_release(spec, self._policy(), key_id, key, out)
            return self.import_artifact(out)

    def inspect(self, digest, kind, public=None):
        with self.ws.snapshot(digest, kind) as path:
            if kind == "ufr":
                return verify_release(path, self._policy())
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

    def _export_path(self, destination):
        output = Path(destination).resolve()
        if any(output.is_relative_to(path) for path in (self.ws.root / "artifacts", self.ws.meta)):
            raise Rejected("OUTPUT_OVERLAP")
        return output

    def export_image(self, digest, destination):
        output = self._export_path(destination)
        with self.ws.snapshot(digest) as source:
            copy_atomic(source, output)
        return {"file": str(output), "digest": digest}

    def export_manifest(self, digest, destination):
        output = self._export_path(destination)
        result = self.inspect(digest, "ufr")
        write_atomic(output, json.dumps(result, indent=2).encode("utf-8"))
        return {"file": str(output), "manifest_digest": result["manifest_digest"]}

    def compare_images(self, left, right):
        """Compare payload offsets independently of signature bytes and envelope lengths."""
        with self.ws.snapshot(left) as first, self.ws.snapshot(right) as second:
            a, b = inspect_image(first), inspect_image(second)
            differing = abs(a["payload_size"] - b["payload_size"])
            first_difference = None
            offset = 0
            with first.open("rb") as x, second.open("rb") as y:
                x.seek(a["envelope_size"])
                y.seek(b["envelope_size"])
                while True:
                    chunk_x, chunk_y = x.read(65536), y.read(65536)
                    shared = min(len(chunk_x), len(chunk_y))
                    if not shared:
                        break
                    if chunk_x[:shared] != chunk_y[:shared]:
                        for i in range(shared):
                            if chunk_x[i] != chunk_y[i]:
                                differing += 1
                                if first_difference is None:
                                    first_difference = offset + i
                    offset += shared
            if first_difference is None and a["payload_size"] != b["payload_size"]:
                first_difference = min(a["payload_size"], b["payload_size"])
            return {
                "left_image": {"digest": left, **a},
                "right_image": {"digest": right, **b},
                "changed_fields": [key for key in a if a[key] != b[key]],
                "different_payload_bytes": differing,
                "first_payload_difference": first_difference,
            }
