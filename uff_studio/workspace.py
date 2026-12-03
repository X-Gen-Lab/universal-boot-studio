"""Workspace presentation preferences, layered on the public Host job store."""

from uff_host.runtime import RuntimeStore


class Workspace(RuntimeStore):
    def __init__(self, root, *, catalog_root=None):
        super().__init__(root)
        self.catalog_root = catalog_root or self.root
        with self.connection() as conn:
            conn.execute("create table if not exists settings (name text primary key, value text not null)")

    def setting(self, name, default=None):
        with self.connection() as c:
            row = c.execute("select value from settings where name=?", (name,)).fetchone()
            return row[0] if row else default

    def configure(self, name, value):
        with self.connection() as c:
            c.execute("insert or replace into settings values (?,?)", (name, value))
