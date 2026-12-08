"""Present bounded, redacted evidence from Host's public journal queries."""

from datetime import datetime, timezone

from uff_host.persistence.journal import JournalQuery
from uff_host.persistence.station import StationStore

PAGE_SIZE = 200
CATEGORY_FILTERS = {
    "diagnostic_events": "all",
    "diagnostic_protocol": "protocol",
    "diagnostic_transactions": "transactions",
    "diagnostic_problems": "problems",
}
EVIDENCE = frozenset({
    "direction", "command", "request", "attempt", "size", "status", "transaction",
    "phase", "stage", "received", "committed", "total", "manifest_digest",
    "plan_digest", "from", "to", "last_result", "confirmed_manifest_digest",
    "security_floor", "version", "expires_at", "trial_attempts",
})


def event_page(workspace, context, source, scope="", category="diagnostic_events", target="",
               kind="", before=None, since="", transaction="", problems_only=False):
    """Return newest-first evidence; the continuation excludes concurrent inserts."""
    if since:
        at = datetime.fromisoformat(since.replace("Z", "+00:00"))
        since = at.astimezone(timezone.utc) if at.tzinfo else at.replace(tzinfo=timezone.utc)
    query = JournalQuery(subject=scope, category=CATEGORY_FILTERS[category], target=target, kind=kind,
                         before=before, since=since or None, problems_only=problems_only,
                         transaction=int(transaction, 16 if transaction.startswith("0x") else 10)
                         if transaction else None, limit=PAGE_SIZE + 1)
    if source == "diagnostic_managed":
        if context is None or not context.database.exists():
            return []
        store = StationStore.open_readonly(context.database, context.station_id)
        entries = store.journal(context.project_id, query)
    else:
        entries = workspace.runtime.journal(query)
    return [dict(cursor=row.cursor, subject=row.subject, sequence=row.sequence, stamp=row.stamp, kind=row.kind,
                 target=row.target or "", task=row.task or "", attempt=row.attempt or "",
                 severity="diagnostic_warning" if row.problem else "diagnostic_info",
                 payload={key: value for key, value in row.payload.items()
                          if key in EVIDENCE and isinstance(value, (str, int, bool, type(None)))})
            for row in entries]


def recent_activity(workspace):
    entries = workspace.runtime.journal(JournalQuery(limit=60))
    return [(entry.stamp[11:19], entry.kind, entry.payload) for entry in reversed(entries)]
