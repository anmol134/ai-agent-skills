"""Per-project transactional metadata and incremental source index."""
import hashlib
import json
import os
import re
import sqlite3
import stat
from collections import Counter
from pathlib import Path
from evidence import source, revision_time
from portability import relative_file

PACKAGE = Path(__file__).resolve().parents[1]


def packed(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def filehash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stat_key(stat, stream=None):
    return packed([stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, revision_time(stat,stream) if stream else stat.st_ctime_ns])


def inside(root, name):
    p = relative_file(name)
    full = root
    for part in p.parts:
        full = full / part
        try:
            info = full.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("linked project entries are forbidden")
        if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
            raise ValueError("hard-linked project files are forbidden")
    return full


FIELDS = {
    "objective": "", "milestone": "", "completed_tasks": [], "decisions": [],
    "authoritative_files": [], "artifact_hashes": {}, "remaining_tasks": [],
    "blockers": [], "failed_approaches": [], "test_results": [], "resume": "",
    "requirements": [], "constraints": [], "evidence": [], "lessons": []
}


CHECKPOINT_MAX_BYTES = 2 * 1024 * 1024
CHECKPOINT_RECOVERY_LIMIT = 128


def checkpoint_json(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate checkpoint key")
            result[key] = value
        return result

    def invalid(_):
        raise ValueError("invalid checkpoint number")

    try:
        return json.loads(text, object_pairs_hook=unique, parse_constant=invalid)
    except (RecursionError, UnicodeError) as error:
        raise ValueError("invalid checkpoint JSON") from error


def checkpoint_shape(patch):
    if type(patch) is not dict or any(k not in FIELDS or type(v) is not type(FIELDS[k])
                                     for k, v in patch.items()):
        raise ValueError("invalid checkpoint field or type")
    count = text_bytes = 0
    stack = [(patch, 0)]
    while stack:
        value, depth = stack.pop()
        count += 1
        if depth > 24 or count > 20000:
            raise ValueError("checkpoint structure exceeds limit")
        kind = type(value)
        if kind is dict:
            if len(value) > 4096 or any(type(k) is not str or len(k) > 512 for k in value):
                raise ValueError("invalid checkpoint map")
            text_bytes += sum(len(k.encode()) for k in value)
            stack.extend((v, depth + 1) for v in value.values())
        elif kind is list:
            if len(value) > 4096:
                raise ValueError("checkpoint list exceeds limit")
            stack.extend((v, depth + 1) for v in value)
        elif kind is str:
            if len(value) > 65536:
                raise ValueError("checkpoint string exceeds limit")
            text_bytes += len(value.encode())
        elif kind is int:
            if value.bit_length() > 256:
                raise ValueError("checkpoint integer exceeds limit")
        elif kind not in (float, bool) and value is not None:
            raise ValueError("invalid checkpoint value")
        if text_bytes > CHECKPOINT_MAX_BYTES:
            raise ValueError("checkpoint exceeds byte limit")
    for lesson in patch.get("lessons", []):
        fields = {"signature", "root_cause", "environment", "correction",
                  "conditions", "preflight", "verification"}
        if (type(lesson) is not dict or set(lesson) != fields
                or not all(type(v) is str and v.strip() for v in lesson.values())):
            raise ValueError("lessons require a verified correction and applicability record")


class Store:
    def __init__(self, project, state):
        adapters = json.loads(Path(os.environ.get("AROCE_PROJECTS", PACKAGE / "adapters/projects.json")).expanduser().read_text(encoding="utf-8-sig"))
        root, self.anchors = adapters.get(project, [project, []])
        self.root = Path(root).expanduser().resolve(strict=True)
        if not self.anchors:
            self.anchors = next((anchors for path, anchors in adapters.values()
                                 if Path(path).expanduser().resolve() == self.root), [])
        if not self.root.is_dir():
            raise ValueError("project must be a directory")
        self.base = Path(state).expanduser().resolve() / digest(os.fsencode(self.root))
        self.base.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.base / "state.sqlite", timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS memory(id INTEGER PRIMARY KEY, body TEXT, sha TEXT);
        CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, stamp TEXT, sha TEXT);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, spec TEXT, status TEXT, attempts INTEGER DEFAULT 0, key TEXT, result TEXT);
        CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, body TEXT);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, day TEXT DEFAULT (date('now')), kind TEXT, body TEXT);
        """)

    def memory(self):
        rows = self.db.execute(
            """SELECT id, CASE WHEN length(CAST(body AS BLOB)) <= ? THEN body END AS body, sha
               FROM memory ORDER BY id DESC LIMIT ?""",
            (CHECKPOINT_MAX_BYTES, CHECKPOINT_RECOVERY_LIMIT),
        )
        saw_revision = False
        for row in rows:
            saw_revision = True
            raw = row["body"]
            if not isinstance(raw, str) or digest(raw.encode()) != row["sha"]:
                continue
            try:
                data = checkpoint_json(raw)
                checkpoint_shape(data)
                # Validate UTF-8 serializability, nonfinite values and legacy omissions.
                packed(data).encode("utf-8", "strict")
                return dict(FIELDS, **data), row["id"]
            except (ValueError, TypeError, UnicodeError, RecursionError):
                continue
        if saw_revision:
            raise ValueError("no valid memory revision in recent recovery window")
        return FIELDS.copy(), 0

    def checkpoint(self, patch, receipt=False, *, expected_revision=None, evidence_only=False):
        checkpoint_shape(patch)
        if expected_revision is not None and (type(expected_revision) is not int or expected_revision < 0):
            raise ValueError("invalid expected revision")
        if evidence_only and (set(patch) != {"evidence"} or not all(type(v) is str for v in patch["evidence"])):
            raise ValueError("untrusted import accepts only evidence strings")
        if len(packed(patch).encode()) > CHECKPOINT_MAX_BYTES:
            raise ValueError("checkpoint exceeds byte limit")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            body, revision = self.memory()
            if expected_revision is not None and revision != expected_revision:
                raise ValueError("checkpoint revision conflict; reread current state")
            if evidence_only:
                evidence = list(body["evidence"])
                known = {v for v in evidence if isinstance(v, str)}
                for value in patch["evidence"]:
                    if value not in known:
                        evidence.append(value)
                        known.add(value)
                patch = {"evidence": evidence}
            if revision and all(packed(body.get(k)) == packed(v) for k, v in patch.items()):
                return {"revision": revision} if receipt else body
            body.update(patch)
            checkpoint_shape(body)
            raw = packed(body)
            if len(raw.encode()) > CHECKPOINT_MAX_BYTES:
                raise ValueError("checkpoint exceeds byte limit")
            row = self.db.execute("INSERT INTO memory(body,sha) VALUES(?,?)", (raw, digest(raw.encode())))
        return {"revision": row.lastrowid} if receipt else body

    def handoff(self, query, budget, environment=None, *, selective=False, focused=False,
                evidence_id=None):
        # This is an explicit caller-selected evidence filter, never inferred from task text.
        if evidence_id is not None and (type(evidence_id) is not str
                or not re.fullmatch(r"\w{1,96}", evidence_id)):
            raise ValueError("evidence-id must be one identifier (letters, digits or underscore)")
        anchor = evidence_id.casefold() if evidence_id is not None else None
        body, revision = self.memory()
        active = {k: body[k] for k in ("requirements", "constraints", "blockers",
                                      "objective", "milestone", "resume") if body.get(k)}
        result = {"revision": revision, "active": active, "recall": []}
        # Match the compact CLI JSON encoding, including its line terminator.
        available = budget - len(json.dumps(result, ensure_ascii=False).encode()) - len(os.linesep)
        if available < 0:
            raise ValueError("active memory exceeds context budget; use resume or raise context_bytes")
        terms = set(re.findall(r"\w+", query.casefold()))
        if not terms and anchor is None:
            return result

        matches = []
        frequency = Counter()
        seen = set()
        for field in ("lessons", "remaining_tasks", "decisions", "test_results", "evidence",
                      "authoritative_files", "artifact_hashes", "failed_approaches", "completed_tasks"):
            values = body.get(field, [])
            if isinstance(values, dict):
                values = [{k: v} for k, v in values.items()]
            for value in values:
                if field == "lessons" and value["environment"] != environment:
                    continue
                key = (field, packed(value))
                if key in seen:
                    continue
                seen.add(key)
                text = value["signature"] if field == "lessons" else key[1]
                words = set(re.findall(r"\w+", text.casefold()))
                if field == "lessons" and not words.issubset(terms):
                    continue
                if anchor is not None and field == "evidence":
                    if anchor not in words:
                        continue
                    hits = {anchor}  # exact matches keep their stored order
                else:
                    hits = terms.intersection(words)
                if hits:
                    matches.append((hits, [field, value]))
                    if (selective or focused) and field == "evidence":
                        frequency.update(hits)
        # A generic word in most matching evidence should not fill the packet
        # when the task also names a distinguishing identifier.
        count = sum(entry[0] == "evidence" for _, entry in matches) if frequency else 0
        specific = {term for term, n in frequency.items() if n * 2 <= count}
        ranked = [(int(entry[0] != "evidence" or not specific or bool(hits & specific)),
                   len(hits), entry) for hits, entry in matches]
        # Reserve space for the largest possible omission count before packing.
        result["omitted"] = len(ranked)
        available -= len(json.dumps(result, ensure_ascii=False).encode()) - (
            budget - available - len(os.linesep))
        if available < 0:
            raise ValueError("active memory exceeds context budget; use resume or raise context_bytes")
        for conf, _, entry in sorted(ranked, key=lambda item: (-item[0], -item[1])):
            if focused and conf == 0:
                continue  # Only drop generic evidence when a rarer query term is observed.
            cost = len(json.dumps(entry, ensure_ascii=False).encode())
            if result["recall"]:
                cost += 2  # comma and space between array entries
            if cost <= available:
                result["recall"].append(entry)
                available -= cost
        result["omitted"] = len(ranked) - len(result["recall"])
        return result

    def event(self, kind, payload):
        self.db.execute("INSERT INTO events(kind,body) VALUES(?,?)", (kind, packed(payload)))

    def index(self, names):
        changed = reads = 0
        for name in names or self.anchors:
            with source(self.root, name) as (stream, info):
                stamp = stat_key(info,stream)
                row = self.db.execute("SELECT stamp,sha FROM files WHERE path=?",(name,)).fetchone()
                if row and row["stamp"] == stamp:
                    continue
                sha = hashlib.file_digest(stream, "sha256").hexdigest()
                if stat_key(os.fstat(stream.fileno()),stream) != stamp:
                    raise ValueError(f"source changed while indexing {name}")
            changed += int(not row or row["sha"] != sha)
            reads += 1
            self.db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?)", (name, stamp, sha))
        self.db.commit()
        return {"files_hashed": reads, "content_changed": changed}

    def context(self, name, start, end, budget, repeat):
        if start < 1 or end < start or budget < 1:
            raise ValueError("invalid range or byte budget")
        self.index([name])
        sha, stamp = self.db.execute("SELECT sha,stamp FROM files WHERE path=?", (name,)).fetchone()
        key = packed([sha, start, end, budget])
        seen = self.db.execute("SELECT 1 FROM events WHERE kind='read' AND body=? LIMIT 1", (packed(key),)).fetchone()
        result = {"path": name, "sha256": sha, "start": start, "requested_end": end}
        if seen and not repeat:
            return dict(result, duplicate=True, expand="repeat with --full")
        lines, used = [], 0
        with source(self.root, name) as (f, info):
            if stat_key(info,f) != stamp:
                raise ValueError("source changed before retrieval")
            n = 1
            while n <= end:
                if n < start:
                    line = f.readline(65536)
                    if not line:
                        break
                    if line.endswith(b"\n"):
                        n += 1
                    continue
                line = f.readline(budget - used + 1)
                if not line:
                    break
                if used + len(line) > budget:
                    result["next_line"] = n
                    break
                lines.append(line.decode("utf-8"))
                used += len(line)
                n += 1
            if stat_key(os.fstat(f.fileno()),f) != stamp:
                raise ValueError(f"source changed while retrieving {name}")
        with self.db:
            self.event("read", key)
        return dict(result, text="".join(lines), bytes=used, end=start + len(lines) - 1)
