"""Read paged diagnostics from the two journals fixed by the Host RC5 SDK lock."""

from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3

PAGE_SIZE = 200
CATEGORY_FILTERS = {
    "diagnostic_events": "",
    "diagnostic_protocol": " AND e.kind='frame'",
    "diagnostic_transactions": """ AND (e.kind LIKE '%intent' OR e.kind IN
        ('progress','status','device_observation','device_progress','device_verified','success'))""",
    "diagnostic_problems": """ AND (e.kind IN ('blocked','waiting_device','interrupted','recovery',
        'rolled_back','failed','resource_wait') OR
        (e.kind IN ('run_state','task_state') AND json_extract(CAST({payload} AS TEXT),'$.to') IN
        ('blocked','recovering','failed','blocked_safety','failed_held')))""",
}
PROBLEM_MATCH = CATEGORY_FILTERS["diagnostic_problems"].removeprefix(" AND ")
EVIDENCE = frozenset({
    "direction", "command", "request", "attempt", "size", "status", "transaction",
    "phase", "stage", "received", "committed", "total", "manifest_digest",
    "plan_digest", "from", "to", "last_result", "confirmed_manifest_digest",
    "security_floor", "version", "expires_at", "trial_attempts",
})


def event_page(workspace, context, source, scope="", category="diagnostic_events", target="",
               kind="", before=None, since="", transaction="", problems_only=False):
    """Return newest-first rows; the continuation excludes concurrent inserts."""
    if since:
        at = datetime.fromisoformat(since.replace("Z", "+00:00"))
        since = at.astimezone(timezone.utc) if at.tzinfo else at.replace(tzinfo=timezone.utc)
    if source == "diagnostic_managed":
        if context is None or not context.database.exists():
            return []
        path = context.database
        payload = "e.payload"
        timestamp = "e.recorded_ms"
        query = ("""SELECT e.rowid AS cursor,e.run AS subject,e.seq AS sequence,e.recorded_ms AS stamp,
                       e.kind,e.job AS target,e.task,e.attempt,e.payload
                    FROM events e JOIN runs r ON r.id=e.run WHERE r.project=?""")
        bindings = [context.project_id]
        scope_field, target_field = "e.run", "e.job"
    else:
        path = workspace.db
        payload = "e.data"
        timestamp = "e.at"
        query = ("""SELECT e.rowid AS cursor,e.job AS subject,e.seq AS sequence,e.at AS stamp,e.kind,
                       json_extract(j.plan,'$.target') AS target,NULL AS task,NULL AS attempt,e.data AS payload
                    FROM events e JOIN jobs j ON j.id=e.job WHERE 1=1""")
        bindings = []
        scope_field, target_field = "e.job", "json_extract(j.plan,'$.target')"
    query += CATEGORY_FILTERS[category].format(payload=payload)
    problem = PROBLEM_MATCH.format(payload=payload)
    if problems_only and category != "diagnostic_problems":
        query += " AND " + problem
    if transaction:
        query += f" AND (CAST({payload} AS TEXT) -> '$.transaction')=?"
        bindings.append(str(int(transaction, 16) if transaction.startswith("0x") else int(transaction)))

    for field, value in ((scope_field, scope), (target_field, target), ("e.kind", kind)):
        if value:
            query += f" AND {field}=?"
            bindings.append(value)
    if since:
        query += f" AND {timestamp}>=?"
        bindings.append(int(since.timestamp() * 1000) if source == "diagnostic_managed"
                        else since.isoformat(timespec="milliseconds"))
    if before is not None:
        query += " AND e.rowid<?"
        bindings.append(before)
    query = query.replace("SELECT e.rowid AS cursor", f"SELECT CASE WHEN {problem} THEN 1 ELSE 0 END AS problem,"
                          "e.rowid AS cursor", 1)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)) as conn:
        conn.row_factory = sqlite3.Row
        rows = [dict(row) for row in conn.execute(query + " ORDER BY e.rowid DESC LIMIT ?", (*bindings, PAGE_SIZE + 1))]
    for row in rows:
        stamp = row["stamp"]
        if isinstance(stamp, int):
            row["stamp"] = datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat(timespec="milliseconds")
        row["severity"] = "diagnostic_warning" if row.pop("problem") else "diagnostic_info"
        raw = json.loads(row["payload"])
        row["payload"] = {key: value for key, value in raw.items()
                          if key in EVIDENCE and isinstance(value, (str, int, bool, type(None)))}
        for key in ("target", "task", "attempt"):
            if row[key] is None:
                row[key] = ""
    return rows
