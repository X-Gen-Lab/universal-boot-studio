"""Fetch pinned upstream release artifacts and verify source provenance and SHA-256."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def verify(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch: {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT/"build"/"wheels")
    parser.add_argument("--verify-only", action="store_true", help="Check offline or rebuilt wheels")
    args = parser.parse_args()
    locks = json.loads((ROOT/"sdk-lock.json").read_text())
    args.directory.mkdir(parents=True, exist_ok=True)
    for role in ("tools", "host"):
        sdk = locks[role]
        path = args.directory/sdk["wheel"]
        if not args.verify_only:
            base = f"https://github.com/{sdk['repository']}/releases/download/{sdk['tag']}/"
            with urlopen(base+"provenance.json", timeout=60) as response:
                provenance = json.load(response)
            if any(provenance.get(k) != sdk[k] for k in ("repository","tag","commit","wheel","sha256","source_date_epoch")):
                raise ValueError(f"Release provenance changed: {role}")
            if not path.exists():
                with tempfile.TemporaryDirectory(dir=args.directory) as tmp:
                    staged = Path(tmp)/path.name
                    with urlopen(base+path.name, timeout=60) as response:
                        staged.write_bytes(response.read())
                    verify(staged, sdk["sha256"])
                    staged.replace(path)
        verify(path, sdk["sha256"])
        print(f"{sdk['tag']}  {path.name}  {sdk['sha256']}")


if __name__ == "__main__":
    main()
