"""Versioned expected engineering configuration and immutable build receipts."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from graphlib import TopologicalSorter
from hashlib import sha256
import json
import re
import sqlite3

from uff_tools.api import RELOCATABLE, parse_semver


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}", value):
        raise ValueError("PROFILE_ID")
    return value


def uint(value, minimum=0, maximum=0xffffffff):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("PROFILE_NUMBER")
    return value


def board_parameters(profile):
    ident, hw, fw, security = (profile[k] for k in ("identity", "hardware", "firmware", "security"))
    identifier(hw["mcu"])
    identifier(hw["architecture"])
    if fw["strategy"] not in {"direct", "staging_copy", "scratch_swap", "ab_xip"}:
        raise ValueError("PROFILE_STRATEGY")
    if security["counter_policy"] != "monotonic":
        raise ValueError("PROFILE_COUNTER")
    parse_semver(fw["minimum_boot"])
    mode = fw["link_mode"]
    if mode not in {"fixed", "relocatable"}:
        raise ValueError("PROFILE_ADDRESS")
    address = RELOCATABLE if mode == "relocatable" else uint(fw["link_address"], maximum=RELOCATABLE - 1)
    return dict(vendor=uint(ident["vendor_id"]), product=uint(ident["product_id"]),
                component=uint(ident["component_id"]), hw_min=uint(hw["revision"]),
                hw_max=hw["revision"], min_boot=fw["minimum_boot"], link_address=address,
                key_id=uint(security["key_id"]), envelope_size=uint(fw.get("envelope_size", 512), 1),
                capacity=uint(fw["capacity"], 1))


def links(edges, nodes, *, acyclic):
    graph = {node: set() for node in nodes}
    if not isinstance(edges, list):
        raise ValueError("PROFILE_TOPOLOGY")
    for edge in edges:
        source, target = edge["from"], edge["requires"]
        if source not in graph or target not in graph or source == target or target in graph[source]:
            raise ValueError("PROFILE_TOPOLOGY")
        graph[source].add(target)
    if acyclic:
        tuple(TopologicalSorter(graph).static_order())


class EngineeringCatalog:
    def __init__(self, workspace):
        self.path = workspace.meta / "engineering.sqlite3"

    @contextmanager
    def connection(self, *, write=False):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0 or write:
                db.execute("BEGIN IMMEDIATE")
                version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.execute("""CREATE TABLE profiles(kind TEXT, id TEXT, revision INTEGER, digest TEXT UNIQUE,
                           document TEXT NOT NULL, PRIMARY KEY(kind,id,revision))""")
                db.execute("""CREATE TABLE builds(id TEXT PRIMARY KEY, artifact TEXT NOT NULL,
                           created TEXT NOT NULL, document TEXT NOT NULL)""")
                db.execute("CREATE INDEX build_artifact ON builds(artifact)")
                db.execute("PRAGMA user_version=1")
            elif version != 1:
                raise ValueError("PROFILE_SCHEMA")
            yield db

    @staticmethod
    def _reference(db, kind, key, pinned):
        identifier(key)
        row = db.execute("""SELECT * FROM profiles WHERE kind=? AND id=? AND (? IS NULL OR digest=?)
                            ORDER BY revision DESC LIMIT 1""", (kind, key, pinned, pinned)).fetchone()
        if row is None:
            raise ValueError("PROFILE_REFERENCE")
        return row["digest"], json.loads(row["document"])

    def save(self, document):
        if not isinstance(document, dict) or type(document.get("schema")) is not int or document["schema"] != 1:
            raise ValueError("PROFILE_SCHEMA")
        document = json.loads(canonical(document))
        if "kind" not in document:
            if "hardware" in document and "firmware" in document:
                document["kind"] = "board"
            elif "components" in document:
                document["kind"] = "product"
        kind = document.get("kind")
        key, revision = identifier(document["id"]), uint(document.get("revision", 1), 1)
        with self.connection(write=True) as db:
            saved = db.execute("SELECT document FROM profiles WHERE kind=? AND id=? AND revision=?",
                               (kind, key, revision)).fetchone()
            old_refs = json.loads(saved[0]).get("references", {}) if saved else {}
            refs = document.get("references", old_refs)
            if not isinstance(refs, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in refs.items()):
                raise ValueError("PROFILE_REFERENCE")
            resolved = {}
            if kind == "board":
                board_parameters(document)
            elif kind == "product":
                roles = set()
                for member in document["components"]:
                    role = identifier(member["id"])
                    if role in roles or type(member["required"]) is not bool:
                        raise ValueError("PROFILE_TOPOLOGY")
                    roles.add(role)
                    resolved[role], _ = self._reference(db, "board", member["board"], refs.get(role))
                if not roles:
                    raise ValueError("PROFILE_TOPOLOGY")
                dependencies = document.get("dependencies", [])
                links(dependencies, roles, acyclic=True)
                for edge in dependencies:
                    if "minimum_version" in edge:
                        parse_semver(edge["minimum_version"])
            elif kind == "station":
                resolved["product"], product = self._reference(db, "product", document["product"], refs.get("product"))
                roles = {m["id"] for m in product["components"]}
                for graph in ("communication", "power", "safety"):
                    links(document.get(graph, []), roles, acyclic=graph == "power")
            elif kind == "instance":
                resolved["product"], _ = self._reference(db, "product", document["product"], refs.get("product"))
            else:
                raise ValueError("PROFILE_KIND")
            if set(refs) - set(resolved):
                raise ValueError("PROFILE_REFERENCE")
            if resolved:
                document["references"] = resolved
            fingerprint = digest(document)
            same = db.execute("SELECT digest FROM profiles WHERE kind=? AND id=? AND revision=?",
                              (kind, key, revision)).fetchone()
            if same:
                if same[0] != fingerprint:
                    raise ValueError("PROFILE_REVISION")
                return fingerprint
            latest = db.execute("SELECT MAX(revision) FROM profiles WHERE kind=? AND id=?", (kind, key)).fetchone()[0]
            if latest is not None and revision <= latest:
                raise ValueError("PROFILE_REVISION")
            db.execute("INSERT INTO profiles VALUES (?,?,?,?,?)", (kind, key, revision, fingerprint, canonical(document)))
            return fingerprint

    def profiles(self, kind=None):
        with self.connection() as db:
            return [dict(row) for row in db.execute(
                "SELECT kind,id,revision,digest FROM profiles WHERE (? IS NULL OR kind=?) ORDER BY kind,id,revision DESC",
                (kind, kind))]

    def document(self, fingerprint):
        with self.connection() as db:
            row = db.execute("SELECT document FROM profiles WHERE digest=?", (fingerprint,)).fetchone()
            if row is None:
                raise ValueError("PROFILE_REFERENCE")
            return json.loads(row[0])

    def record(self, receipt, board):
        created = datetime.now(timezone.utc).isoformat()
        document = {**receipt, "board_profile_digest": board}
        with self.connection(write=True) as db:
            if board and not db.execute("SELECT 1 FROM profiles WHERE digest=? AND kind='board'", (board,)).fetchone():
                raise ValueError("PROFILE_REFERENCE")
            db.execute("INSERT OR IGNORE INTO builds VALUES (?,?,?,?)",
                       (digest(document), receipt["artifact_digest"], created, canonical(document)))

    def builds(self, artifact):
        with self.connection() as db:
            return [dict(id=row["id"], created_at=row["created"], **json.loads(row["document"]))
                    for row in db.execute("SELECT * FROM builds WHERE artifact=? ORDER BY created,id", (artifact,))]
