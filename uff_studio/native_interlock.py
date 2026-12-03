"""File-backed test fixture for the Native demo station only."""

from pathlib import Path
import sys


def main(args):
    path, verb, fleet, digest = args
    marker = Path(path)
    expected = fleet + "/" + digest
    if verb == "hold":
        try:
            with marker.open("x") as file:
                file.write(expected)
        except FileExistsError:
            return marker.read_text() == expected
        return True
    if verb == "release":
        if marker.exists():
            if marker.read_text() != expected:
                return False
            marker.unlink()
        return True
    return False


if __name__ == "__main__":
    raise SystemExit(0 if main(sys.argv[1:]) else 1)
