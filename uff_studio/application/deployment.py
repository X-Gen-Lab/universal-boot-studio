"""Read-side deployment reports shared by History and the run workspace."""

from dataclasses import dataclass
import json
from pathlib import Path

from ..files import write_atomic
from ..runtime.projections import RunProjection


def run_report(context, run_id):
    store = context.monitor()
    plan = store.plan(run_id)
    if plan.project_id != context.project_id:
        raise ValueError("DEPLOYMENT_PROJECT")
    current = RunProjection(plan, run_id).frame(store)
    return {
        "run_id": current.run_id, "state": current.state, "hold": current.fleet,
        "plan_digest": current.plan.digest, "plan": json.loads(current.plan.canonical_bytes()),
        "build_records": {job.id: context.workspace.engineering.builds(job.artifact_digest) for job in plan.jobs},
        "tasks": current.states, "latest_attempts": current.last_attempt,
        "events": [{"sequence": event.sequence, "task": event.task_id, "job": event.job_id,
                    "attempt": event.attempt_id, "kind": event.kind, "recorded_ms": event.recorded_ms,
                    "payload": event.payload}
                   for event in store.events(run_id) if event.sequence <= current.cursor],
    }


def export_run(context, run_id, destination):
    path = Path(destination).resolve()
    if (path in {context.database, context.interlock}
            or any(path.is_relative_to(root) for root in (context.workspace.meta,
                                                         context.workspace.root / "artifacts"))):
        raise ValueError("OUTPUT_OVERLAP")
    write_atomic(path, json.dumps(run_report(context, run_id), indent=2, ensure_ascii=False).encode("utf-8"))
    return {"file": str(path)}


@dataclass(frozen=True)
class CommandAvailability:
    """UI prerequisites in display order. Host rechecks authority at execution."""
    missing: tuple[str, ...]

    @classmethod
    def check(cls, *conditions):
        return cls(tuple(reason for satisfied, reason in conditions if not satisfied))

    @property
    def enabled(self):
        return not self.missing
