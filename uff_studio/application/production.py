"""Traceable Native batches prepared from fixture recipes and scanned labels."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
from uuid import uuid4

from uff_host.api import Rejected


@dataclass(frozen=True)
class Recipe:
    name: str
    station: str
    fixtures: tuple[tuple[str, str], ...]

    @classmethod
    def load(cls, path, station, images):
        with Path(path).open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError("PRODUCTION_RECIPE")
        try:
            recipe = json.loads(raw)
            name, fixtures = recipe["name"], recipe["fixtures"]
            if (set(recipe) != {"schema", "name", "station", "fixtures"} or recipe["schema"] != 1
                    or recipe["station"] != station.instance or not isinstance(name, str)
                    or not name.strip() or len(name) > 100 or not isinstance(fixtures, dict)
                    or not 1 <= len(fixtures) <= 100 or not fixtures.keys() <= station.endpoints.keys()
                    or any(not isinstance(d, str) or d not in images for d in fixtures.values())):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise ValueError("PRODUCTION_RECIPE") from None
        return cls(name, station.instance, tuple(sorted(fixtures.items())))

    def scanned(self, scans):
        labels = {target: value.strip() for target, value in scans.items()}
        if (not labels or not labels.keys() <= dict(self.fixtures).keys()
                or len(set(labels.values())) != len(labels)
                or any(not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", label) for label in labels.values())):
            raise Rejected("PRODUCTION_SCAN")
        return labels


@dataclass(frozen=True)
class Batch:
    id: str
    recipe: str
    station: str
    plan_digest: str
    labels: tuple[tuple[str, str], ...]

    @classmethod
    def prepare(cls, recipe, scans, plan):
        labels = recipe.scanned(scans)
        if recipe.station != plan.station_id or {
            job.device_id: job.artifact_digest for job in plan.jobs
        } != {target: dict(recipe.fixtures)[target] for target in labels}:
            raise Rejected("PRODUCTION_BINDING")
        return cls(uuid4().hex, recipe.name, recipe.station, plan.digest, tuple(sorted(labels.items())))

    def register(self, workspace, project_id, operator):
        body = json.dumps({"recipe": self.recipe, "station": self.station, "plan_digest": self.plan_digest,
                           "labels": dict(self.labels), "project_id": project_id, "operator": operator})
        with workspace.connection() as conn:
            conn.execute("insert into production_batches (id, data) values (?,?)", (self.id, body))

    def link(self, workspace, run_id):
        with workspace.connection() as conn:
            conn.execute("update production_batches set run=? where id=?", (run_id, self.id))


def trace_rows(context):
    if context is None or not context.database.exists():
        return []
    store = context.store()
    runs = {run.id: run for run in store.runs(context.project_id)}
    with store._connection() as db:
        created_runs = {row["request_key"]: row["id"] for row in db.execute(
            "SELECT id, request_key FROM runs WHERE project=? AND state='created'", (context.project_id,)
        )}
    rows = []
    for batch in context.workspace.rows("select * from production_batches order by rowid desc limit 100"):
        data = json.loads(batch["data"])
        if (data["station"], data["project_id"]) != (context.station_id, context.project_id):
            continue
        run = runs.get(batch["run"] or created_runs.get(batch["id"]))
        tasks = store.task_states(run.id) if run else {}
        for target, label in data["labels"].items():
            result = tasks.get(f"{target}/confirm", "created")
            rows.append(dict(batch=batch["id"], run=run.id if run else "", name=data["recipe"],
                             target=target, serial_label=label, operator=data["operator"],
                             state=result, digest=data["plan_digest"]))
    return rows


def recover_batch_link(workspace, store, plan, run_id):
    """Fix a crash between Host submission and recording the Studio run pointer."""
    with store._connection() as db:
        run = db.execute("SELECT request_key FROM runs WHERE id=? AND project=?",
                         (run_id, plan.project_id)).fetchone()
    if run is None:
        raise Rejected("PRODUCTION_BINDING")
    with workspace.connection() as conn:
        batch = conn.execute("select run, data from production_batches where id=?",
                             (run["request_key"],)).fetchone()
        if batch is None:
            return  # Host CLI runs have no Studio intake.
        data = json.loads(batch["data"])
        if (batch["run"] not in {None, run_id}
                or (data["project_id"], data["plan_digest"]) != (plan.project_id, plan.digest)):
            raise Rejected("PRODUCTION_BINDING")
        conn.execute("update production_batches set run=? where id=?", (run_id, run["request_key"]))
