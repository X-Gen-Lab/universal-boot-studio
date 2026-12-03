"""Project catalog for a workspace. Each project owns its Host store and journal."""
import sqlite3
from uuid import UUID, uuid4

from uff_host.api import Rejected
from .workspace import Workspace


class Projects:
    DEFAULT = "default"

    def __init__(self, root_workspace):
        self.root = root_workspace
        with self.root.connection() as db:
            db.execute("""create table if not exists projects (
                id text primary key, name text not null unique, version integer not null)""")

    def names(self):
        return self.root.rows("select id, name from projects order by name")

    def create(self, name):
        name = name.strip()
        if not name or len(name) > 100:
            raise Rejected("PROJECT_NAME")
        project_id = uuid4().hex
        try:
            with self.root.connection() as db:
                db.execute("insert into projects values (?, ?, 1)", (project_id, name))
        except sqlite3.IntegrityError as exc:
            raise Rejected("PROJECT_NAME") from exc
        return project_id

    def open(self, project_id):
        if project_id == self.DEFAULT:
            return self.root
        rows = self.root.rows("select version from projects where id=?", (project_id,))
        if not rows or rows[0]["version"] != 1:
            raise Rejected("PROJECT_VERSION")
        if UUID(project_id).hex != project_id:
            raise Rejected("PROJECT_VERSION")
        directory = self.root.meta / "projects" / project_id
        if directory.resolve() != directory:
            raise Rejected("PROJECT_VERSION")
        return Workspace(directory, catalog_root=self.root.root)

    def last(self):
        return self.root.setting("active_project", self.DEFAULT)

    def remember(self, project_id):
        self.root.configure("active_project", project_id)
