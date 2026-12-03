from contextlib import contextmanager
from pathlib import Path
import os
import shutil
import tempfile


@contextmanager
def atomic_writer(path):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        name = Path(f.name)
    try:
        with name.open("wb") as stream:
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def copy_atomic(source, dest):
    with atomic_writer(dest) as out, source.open("rb") as inp:
        shutil.copyfileobj(inp, out)


def write_atomic(dest, data):
    with atomic_writer(dest) as out:
        out.write(data)
