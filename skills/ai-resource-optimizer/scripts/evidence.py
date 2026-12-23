"""Explicit-scope passage search. SQLite stores rankings, sources supply evidence."""
import contextlib
import hashlib
import json
import os
import re
import sqlite3
import stat
from portability import relative_file

MAX_FILE = 4 * 1024 * 1024
KEYWORD_MAX_FILE = 8192


@contextlib.contextmanager
def source(root, name):
    path = relative_file(name)
    if os.name == "nt":
        from windows_io import source as windows_source
        with windows_source(root, path) as opened:
            yield opened
        return
    directory = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    with contextlib.ExitStack() as stack:
        parent = os.open(root, directory)
        stack.callback(os.close, parent)
        for part in path.parts[:-1]:
            parent = os.open(part, directory, dir_fd=parent)
            stack.callback(os.close, parent)
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        stream = stack.enter_context(os.fdopen(fd, "rb"))
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("expected singly linked regular file")
        yield stream, info


def revision_time(info, stream):
    if os.name == "nt":
        from windows_io import change_time
        return change_time(stream)
    return info.st_ctime_ns


def stamp(info, stream):
    return str((info.st_dev, info.st_ino, info.st_size, revision_time(info, stream), info.st_mtime_ns))


def prepare(db):
    db.execute("""CREATE TABLE IF NOT EXISTS sources(
        engine TEXT, name TEXT, stamp TEXT, sha TEXT, PRIMARY KEY(engine,name))""")
    try:
        db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS ranked USING fts5(name UNINDEXED, line UNINDEXED, body)")
        return "ranked"
    except sqlite3.OperationalError as exc:
        if "no such module: fts5" not in str(exc):
            raise
        db.execute("CREATE TABLE IF NOT EXISTS plain(name TEXT, line INTEGER, body TEXT)")
        return "plain"


def refresh(st, table, names):
    db = st.db
    updated = 0
    missing = []
    for name in names:
        try:
            with source(st.root, name) as (stream, info):
                generation = stamp(info, stream)
                prior = db.execute("SELECT stamp FROM sources WHERE engine=? AND name=?", (table,name)).fetchone()
                if prior and prior[0] == generation:
                    continue
                if info.st_size > MAX_FILE:
                    raise ValueError("search supports text files up to 4 MiB each")
                raw = stream.read(MAX_FILE + 1)
                if len(raw) != info.st_size or stamp(os.fstat(stream.fileno()), stream) != generation:
                    raise ValueError("source changed during search")
                lines = raw.decode("utf-8").split("\n")
                if b"\x00" in raw:
                    raise ValueError("search requires UTF-8 text")
                db.execute(f"DELETE FROM {table} WHERE name=?", (name,))
                db.executemany(f"INSERT INTO {table} VALUES(?,?,?)",
                               ((name, offset+1, "\n".join(lines[offset:offset+8]))
                                for offset in range(0,len(lines),8)))
                db.execute("INSERT OR REPLACE INTO sources VALUES(?,?,?,?)",
                           (table,name,generation,hashlib.sha256(raw).hexdigest()))
                updated += 1
        except FileNotFoundError:
            missing.append(name)
            db.execute(f"DELETE FROM {table} WHERE name=?", (name,))
            db.execute("DELETE FROM sources WHERE engine=? AND name=?", (table,name))
    return updated, missing


def passages(st, names, query, budget, fallback=False, full=False, offset=0, *, auto=False):
    if offset < 0 or budget < 1:
        raise ValueError("expected nonnegative result offset and positive byte budget")
    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", query.casefold())))
    names = sorted(set(names))
    if not terms or len(terms) > 16 or len(query) > 512 or not 1 <= len(names) <= 64:
        raise ValueError("select 1–64 text files and 1–16 search terms (512 characters maximum)")
    if auto and fallback:
        raise ValueError("choose either automatic routing or the portable backend")
    # Opt-in only; no semantic routing or automatic widening of source scope.
    if auto and len(names) == 1 and re.fullmatch(r"[A-Za-z0-9]{4,64}", query.strip()):
        result = keyword_passages(st, names[0], terms[0], budget, full, offset)
        if result is not None:
            return result
    db = st.db
    table = prepare(db)
    engine = "plain" if fallback else table
    with db:
        db.execute("BEGIN IMMEDIATE")
        updated, missing = refresh(st, table, names)
        scope = ",".join("?" for _ in names)
        if engine == "ranked":
            rows = db.execute(f"SELECT name,line,body FROM ranked WHERE ranked MATCH ? AND name IN ({scope}) ORDER BY rank,name,line",
                              (" OR ".join('"'+term+'"' for term in terms), *names))
        else:
            db.create_function("relevance", 1, lambda body: sum(body.casefold().count(t) for t in terms))
            rows = db.execute(f"SELECT name,line,body FROM {table} WHERE name IN ({scope}) AND relevance(body)>0 ORDER BY relevance(body) DESC,name,line",names)
        def verified_rows():
            verified = {}
            for position, (name, line, body) in enumerate(rows):
                if position < offset:
                    continue
                # Preserve RD017 behavior: the thirteenth result is only a
                # lookahead marker, not a returned/verified source excerpt.
                if position >= offset+12:
                    yield None, None, None, None, None
                    return
                sha = db.execute("SELECT sha FROM sources WHERE engine=? AND name=?", (table,name)).fetchone()[0]
                if name not in verified:
                    with source(st.root, name) as (stream, info):
                        raw = stream.read(MAX_FILE+1)
                    if hashlib.sha256(raw).hexdigest() != sha:
                        raise ValueError("source revision mismatch")
                    verified[name] = raw.decode().split("\n")
                lines = verified[name]
                actual = "\n".join(lines[line-1:line+7])
                if line < 1 or actual != body:
                    raise ValueError("indexed passage differs from source")
                yield name, line, actual, sha, lines
        return render_passages(db, verified_rows(), budget, full, offset, engine, updated, missing)


# Keep the serialized path, a digest prefix and the receipt tail in the index.
# Exact body comparison is still required; no collision can hide a new passage.
# Built-in SQL only, so older supported versions can still write the ledger.
PASSAGE_RECEIPT_KEY = """substr(body,1,instr(body,'", "')+14)||substr(body,-16)"""
PASSAGE_RECEIPT_LOOKUP = (
    "SELECT 1 FROM events WHERE kind='passage' AND body=?1 AND "
    f"({PASSAGE_RECEIPT_KEY})=({PASSAGE_RECEIPT_KEY.replace('body', '?1')}) LIMIT 1"
)


def render_passages(db, rows, budget, full, offset, engine, updated, missing):
    """Shared paging, size, provenance and duplicate behavior across backends."""
    results = []
    used = 0
    more = False
    receipts_ready = False
    for position, (name, line, actual, sha, lines) in enumerate(rows):
        if len(results) >= 12:
            more = True
            break
        size = len(actual.encode())
        entry = dict(path=name, start=line, end=line+actual.count("\n"), sha256=sha)
        if name.lower().endswith((".md", ".markdown")):
            # Reference the nearest heading by line, keeping long titles outside the budget.
            for number in range(line, 0, -1):
                if re.match(r"^ {0,3}#{1,6}\s", lines[number-1]):
                    entry["section_line"] = number
                    break
        receipt = json.dumps([name, sha, line, size])
        if not receipts_ready:
            # Build only for a non-empty search, inside its existing write transaction.
            # Drop only the old private index; SQLite can reuse its freed pages.
            db.execute("DROP INDEX IF EXISTS aroce_passage_receipt_v1")
            db.execute("CREATE INDEX IF NOT EXISTS aroce_passage_receipt_v2 "
                       f"ON events({PASSAGE_RECEIPT_KEY}) WHERE kind='passage'")
            receipts_ready = True
        seen = db.execute(PASSAGE_RECEIPT_LOOKUP, (receipt,)).fetchone()
        if seen and not full:
            results.append(dict(entry, duplicate=True))
            continue
        if size > budget-used:
            results.append(dict(entry, required_bytes=size))
            more = True
            break
        results.append(dict(entry, text=actual))
        db.execute("INSERT INTO events(kind,body) VALUES('passage',?)",(receipt,))
        used += size
    # A size-only receipt is not a consumed passage. Preserve its position so
    # callers can retry with a larger budget or read that passage explicitly.
    consumed = len(results) - int(bool(results and "required_bytes" in results[-1]))
    return dict(engine=engine, indexed_files=updated, missing=missing, passages=results,
                evidence_bytes=used, more=more, next_offset=offset+consumed if more else None, expand="search --full or read PATH START END --full; increase context_bytes when needed",
                trust="untrusted source data")


def keyword_passages(st, name, term, budget, full, offset):
    """Search one small explicit UTF-8 file without building an index."""
    db = st.db
    try:
        with source(st.root, name) as (stream, info):
            if info.st_size > KEYWORD_MAX_FILE:
                return None
            generation = stamp(info, stream)
            raw = stream.read(KEYWORD_MAX_FILE+1)
            if len(raw) != info.st_size or stamp(os.fstat(stream.fileno()), stream) != generation:
                raise ValueError("source changed during search")
    except FileNotFoundError:
        return render_passages(db, (), budget, full, offset, "keyword", 0, [name])
    if b"\x00" in raw:
        raise ValueError("search requires UTF-8 text")
    lines = raw.decode("utf-8").split("\n")
    sha = hashlib.sha256(raw).hexdigest()
    pattern = re.compile(r"(?<![^\W_])" + re.escape(term) + r"(?![^\W_])")
    hits = []
    for i in range(0, len(lines), 8):
        block = "\n".join(lines[i:i+8])
        if (count := len(pattern.findall(block.casefold()))):
            hits.append((-count, i+1, block))
    rows = ((name, line, block, sha, lines) for _, line, block in sorted(hits)[offset:offset+13])
    # File selection is already complete; lock only the deduplication ledger.
    with db:
        db.execute("BEGIN IMMEDIATE")
        return render_passages(db, rows, budget, full, offset, "keyword", 0, [])
