"""Workspace presentation preferences, layered on the public Host job store."""

from contextlib import contextmanager
from hashlib import file_digest
from pathlib import Path
import re
import tempfile

from .application.profiles import EngineeringCatalog
from uff_host.api import Rejected
from uff_host.runtime import RuntimeStore, stamp


class Workspace:
    def __init__(self, root, *, catalog_root=None):
        self.runtime = RuntimeStore(root)
        self.root, self.meta, self.store = self.runtime.root, self.runtime.meta, self.runtime.store
        self.db = self.runtime.db
        self.connection, self.rows = self.runtime.connection, self.runtime.rows
        self.artifacts, self.jobs = self.runtime.artifacts, self.runtime.jobs
        self.job, self.report = self.runtime.job, self.runtime.report
        self.path, self.snapshot, self.import_file = self.runtime.path, self.runtime.snapshot, self.runtime.import_file
        self.create_job, self.events, self.record = self.runtime.create_job, self.runtime.events, self.runtime.record
        self.read_events = self.runtime.read_events
        self.engineering = EngineeringCatalog(self)
        self.catalog_root = catalog_root or self.root
        self.raw = self.root / "artifacts" / "sources"
        self.raw.mkdir(exist_ok=True)
        with self.connection() as conn:
            conn.execute("create table if not exists settings (name text primary key, value text not null)")
            conn.execute("""create table if not exists firmware_sources (
                digest text not null, kind text not null, name text not null,
                size integer not null, added text not null, primary key(digest, kind))
            """)

            conn.execute("""create table if not exists production_batches (
                id text primary key, data text not null, run text unique)
            """)

    def setting(self, name, default=None):
        with self.connection() as c:
            row = c.execute("select value from settings where name=?", (name,)).fetchone()
            return row[0] if row else default

    def configure(self, name, value):
        with self.connection() as c:
            c.execute("insert or replace into settings values (?,?)", (name, value))

    def sources(self):
        return self.rows("select * from firmware_sources order by added desc")

    def import_source(self, source):
        from .files import copy_atomic

        source = Path(source)
        kind = source.suffix.lower().lstrip(".")
        if kind not in {"bin", "hex", "ihex", "elf", "axf"}:
            raise Rejected("FORMAT")
        with tempfile.TemporaryDirectory(dir=self.meta) as temp:
            staged = Path(temp) / source.name
            copy_atomic(source, staged)
            with staged.open("rb") as reader:
                digest = file_digest(reader, "sha256").hexdigest()
            dest = self.source_path(digest, kind)
            if not dest.exists():
                copy_atomic(staged, dest)
            with dest.open("rb") as reader:
                if file_digest(reader, "sha256").hexdigest() != digest:
                    raise Rejected("DIGEST")
            with self.connection() as conn:
                conn.execute(
                    "insert or ignore into firmware_sources values (?,?,?,?,?)",
                    (digest, kind, source.name, staged.stat().st_size, stamp()),
                )
        return digest

    def source_path(self, digest, kind):
        if (not re.fullmatch(r"[a-f0-9]{64}", digest)
                or kind not in {"bin", "hex", "ihex", "elf", "axf"}):
            raise Rejected("FORMAT")
        return self.raw / f"{digest}.{kind}"

    @contextmanager
    def source_snapshot(self, digest, kind):
        from .files import copy_atomic

        rows = self.rows("select name from firmware_sources where digest=? and kind=?", (digest, kind))
        if not rows:
            raise Rejected("FORMAT")
        with tempfile.TemporaryDirectory(dir=self.meta) as temp:
            dest = Path(temp) / Path(rows[0]["name"]).name
            copy_atomic(self.source_path(digest, kind), dest)
            with dest.open("rb") as reader:
                if file_digest(reader, "sha256").hexdigest() != digest:
                    raise Rejected("DIGEST")
            yield dest
