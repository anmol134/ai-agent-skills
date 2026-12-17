"""Run trusted, bounded local recipes in new scratch directories."""
from portability import worker_lock, executable
import graphlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from store import PACKAGE, digest, filehash, inside, packed
from supervise import CAPTURE_FAILURE_EXIT, LOG_LIMIT_EXIT


def graph(specs):
    g = graphlib.TopologicalSorter()
    for name, s in specs.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name):
            raise ValueError("invalid job id")
        if set(s.get("deps", [])) - specs.keys():
            raise ValueError(f"unknown dependency in {name}")
        g.add(name, *s.get("deps", []))
    return list(g.static_order())


def submit(st, batch):
    if not isinstance(batch, list) or not batch:
        raise ValueError("expected a nonempty job list")
    with st.db:
        st.db.execute("BEGIN IMMEDIATE")
        for s in batch:
            name = s["id"]
            if s.get("kind", "local") not in ("local", "ai", "human"):
                raise ValueError("unknown kind")
            if "operation" in s:
                if s.get("operation") != "readme-size" or set(s) != {"id", "operation"}:
                    raise ValueError("readme-size accepts only id and operation")
            elif s.get("kind", "local") == "local":
                if not isinstance(s["argv"], list) or not s["argv"] or not all(isinstance(a, str) for a in s["argv"]):
                    raise ValueError("expected argv array")
                retries = s.get("retries", 0)
                if type(retries) is not int or not (1 <= s.get("timeout", 60) <= 86400 and 0 <= retries <= 4):
                    raise ValueError("timeout or retries out of bounds")
                if not isinstance(s["inputs"], list) or not isinstance(s["outputs"], dict) or not s["outputs"]:
                    raise ValueError("declare inputs and output validators")
                for p in [*s["inputs"], *s["outputs"]]:
                    if not isinstance(p, str) or Path(p).as_posix() != p.replace(os.sep, "/") or p == ".":
                        raise ValueError("use normalized relative file paths")
                    if Path(p).parts and os.path.normcase(Path(p).parts[0]) == "deps":
                        raise ValueError("deps/ is reserved")
                    inside(st.root, p)
                paths = [*s["inputs"], *s["outputs"]]
                if len({Path(p) for p in paths}) != len(paths):
                    raise ValueError("duplicate or overlapping recipe paths")
                for rule in s["outputs"].values():
                    if rule not in ("json", "nonempty") and not re.fullmatch(r"sha256:[a-f0-9]{64}", rule):
                        raise ValueError("unknown validator")
                if "max_age_seconds" in s and (type(s["max_age_seconds"]) != int or s["max_age_seconds"] < 0):
                    raise ValueError("expected nonnegative cache age")
                if not s.get("tool_version"):
                    raise ValueError("declare tool_version and all relevant runtime dependencies")
            old = st.db.execute("SELECT spec FROM jobs WHERE id=?", (name,)).fetchone()
            if old and old[0] != packed(s):
                raise ValueError(f"immutable job id {name}, use a new id for a changed recipe")
            st.db.execute("INSERT OR IGNORE INTO jobs(id,spec,status) VALUES(?,?,'queued')", (name, packed(s)))
        graph({r[0]: json.loads(r[1]) for r in st.db.execute("SELECT id,spec FROM jobs")})
    return {"submitted": len(batch)}


def validate(path, rule):
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f"missing or empty output {path.name}")
    if rule == "json":
        json.loads(path.read_bytes())
    sha = filehash(path)
    if rule.startswith("sha256:") and rule[7:] != sha:
        raise ValueError(f"hash mismatch for {path.name}")
    return sha


def blob(st, sha):
    if not re.fullmatch("[a-f0-9]{64}", sha):
        raise ValueError("invalid blob digest")
    return st.base / "blobs" / sha


def install_blob(st, path, sha):
    dest = blob(st, sha)
    dest.parent.mkdir(exist_ok=True)
    if dest.exists() and filehash(dest) == sha:
        return
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        with path.open("rb") as source:
            shutil.copyfileobj(source, f)
        f.flush()
        os.fsync(f.fileno())
    if filehash(Path(f.name)) != sha:
        Path(f.name).unlink()
        raise ValueError("output changed during capture")
    os.replace(f.name, dest)


def valid_cache(st, row, rules):
    if not row:
        return None
    try:
        entry = json.loads(row[0])
        if set(entry["outputs"]) == rules.keys() and all(
            validate(blob(st, sha), rules[p]) == sha for p, sha in entry["outputs"].items()
        ):
            return entry
    except (KeyError, OSError, ValueError, TypeError):
        pass
    return None


def save(st, name, status, attempts, key, result):
    with st.db:
        st.db.execute("UPDATE jobs SET status=?, attempts=?, key=?, result=? WHERE id=?",
                      (status, attempts, key, packed(result), name))


def summarize(log):
    # Elide only complete progress counters. Keep unknown lines and diagnostic context.
    hits, count, preview, used, progress = [], 0, [], 0, 0
    overflow = False
    with log.open("rb") as stream:
        for line in stream:
            if re.fullmatch(rb"(?:Progress: )?[0-9]{1,3}%\s*", line):
                progress += 1
                continue
            if re.search(rb"warn|error|fail|traceback|assert", line, re.I):
                count += 1
                if len(hits) < 12:
                    hits.append(line[:320].decode(errors="replace").strip())
            if used + len(line) <= 3000 and not overflow:
                preview.append(line.decode(errors="replace"))
                used += len(line)
            else:
                overflow = True
    return dict(log=str(log), diagnostics=hits, diagnostic_lines=count, preview="".join(preview),
                progress_lines=progress, requires_log_review=overflow,
                expand="log-range JOB OFFSET", raw_bytes=log.stat().st_size)


def capture_review_required(row):
    return row["status"] == "failed" and json.loads(row["result"] or "{}").get("capture_review_required") is True


def execute(st, s, deps, row):
    name = s["id"]
    if capture_review_required(row):
        return None  # explicitly reset with retry after reviewing the prior run
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
    exe = executable(s["argv"][0])
    if os.name == "nt":
        env.update({k: os.environ[k] for k in ("SystemRoot","TEMP","TMP","USERPROFILE") if k in os.environ})
    inputs = {p: filehash(inside(st.root, p)) for p in s["inputs"]}
    recipe = {k: v for k, v in s.items() if k not in ("id", "timeout", "retries")}
    head = subprocess.run([executable("git"), "-C", str(st.root), "rev-parse", "HEAD"], capture_output=True, timeout=5)
    key = digest(packed([2, recipe, inputs, head.stdout.decode().strip(), env,
                         exe, filehash(Path(exe)), deps]).encode())
    cached = valid_cache(st, st.db.execute("SELECT body FROM cache WHERE key=?", (key,)).fetchone(), s["outputs"])
    attempts = row["attempts"] if row["key"] == key else 0
    freshness = s.get("max_age_seconds")
    expired = bool(cached and freshness is not None and time.time() - cached.get("validated_at", 0) >= freshness)
    if cached and not expired:
        save(st, name, "cached", attempts, key, cached)
        return cached["outputs"]
    # Allow revalidation to rebuild a damaged cache from the original recipe.
    if row["status"] in ("cached", "done"):
        attempts = 0
    limit = 1 + s.get("retries", 0)
    if attempts >= limit:
        result = json.loads(row["result"] or "{}")
        result["action"] = "inspect failure, then retry explicitly or submit a corrected recipe"
        save(st, name, "failed", attempts, key, result)
        return None
    runs = st.base / "runs"
    runs.mkdir(exist_ok=True)
    while attempts < limit:
        attempts += 1
        run = Path(tempfile.mkdtemp(dir=runs, prefix=name + "-"))
        stage = run / "work"
        stage.mkdir()
        log = run / "process.log"
        save(st, name, "running", attempts, key, {"log": str(log)})
        code = None
        start = time.monotonic()
        try:
            for p, sha in inputs.items():
                dest = inside(stage, p)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(inside(st.root, p), dest)
                if filehash(dest) != sha:
                    raise ValueError("input changed during staging")
            for dep, artifacts in deps.items():
                for p, sha in artifacts.items():
                    dest = inside(stage, f"deps/{dep}/{p}")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(blob(st, sha), dest)
            with log.open("wb") as f:
                code = subprocess.call([sys.executable, str(PACKAGE / "scripts/supervise.py"),
                                        str(s.get("timeout", 60)), exe, *s["argv"][1:]],
                                       cwd=stage, stdout=f, stderr=subprocess.STDOUT, env=env)
            if code:
                raise ValueError(f"exit {code}")
            outputs = {p: validate(inside(stage, p), rule) for p, rule in s["outputs"].items()}
            if any(filehash(inside(st.root, p)) != sha for p, sha in inputs.items()):
                raise ValueError("project inputs changed during execution")
            for p, sha in outputs.items():
                install_blob(st, inside(stage, p), sha)
            result = dict(summarize(log), outputs=outputs, exit_status=code, seconds=time.monotonic()-start, validated_at=time.time())
            with st.db:
                st.db.execute("INSERT OR REPLACE INTO cache VALUES(?,?)", (key, packed(result)))
                st.event("local_success", {"id": name})
            save(st, name, "done", attempts, key, result)
            shutil.rmtree(stage, ignore_errors=True)
            return outputs
        except (ValueError, OSError) as exc:
            result = summarize(log) if log.exists() else {}
            capture_stopped = code in (LOG_LIMIT_EXIT, CAPTURE_FAILURE_EXIT)
            failure = dict(result, error=str(exc), exit_status=code,
                           action="inspect full log and declared inputs")
            if capture_stopped:
                failure.update(capture_review_required=True,
                               action="log capture stopped; inspect output and explicitly retry if appropriate")
            save(st, name, "failed", attempts, key, failure)
            if capture_stopped:
                return None
    return None


def readme_size(st, name):
    # Query a single directory entry without opening it or following a link.
    info = (st.root / "README.md").lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("README.md must be a regular, singly linked file")
    data = packed({"bytes": info.st_size}).encode()
    sha = digest(data)
    dest = blob(st, sha)
    dest.parent.mkdir(exist_ok=True)
    try:
        blob_info = dest.lstat()
    except FileNotFoundError:
        cached = False
    else:
        if not stat.S_ISREG(blob_info.st_mode) or blob_info.st_nlink != 1:
            raise ValueError("unexpected cache entry in private state")
        cached = filehash(dest) == sha
    if not cached:
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(stream.name, dest)
    outputs = {"size.json": sha}
    save(st, name, "cached" if cached else "done", 0, sha, {"outputs": outputs})
    return outputs


def run(st, trusted=()):
    with worker_lock(st.base):
        rows = {r["id"]: r for r in st.db.execute("SELECT * FROM jobs")}
        specs = {k: json.loads(r["spec"]) for k, r in rows.items()}
        finished = {}
        for name in graph(specs):
            s = specs[name]
            row = rows[name]
            # Preserve the prior capture failure (and its diagnostics) even when
            # this invocation has no trust grant or a dependency is unavailable.
            if capture_review_required(row):
                continue
            deps = {d: finished[d] for d in s.get("deps", []) if d in finished}
            if len(deps) != len(s.get("deps", [])):
                save(st, name, "blocked", row["attempts"], row["key"], {"action": "resolve prerequisite"})
                continue
            if s.get("kind", "local") == "local" and "operation" not in s and name not in trusted:
                save(st, name, "blocked", row["attempts"], row["key"], {"action":"inspect argv, then explicitly authorize this job with --trust-command ID"})
                continue
            if s.get("kind", "local") != "local":
                external = json.loads(row["result"] or "{}")
                if row["status"] == "accepted" and external.get("deps") == deps:
                    path = inside(st.root, external["path"])
                    if path.is_file() and filehash(path) == external["sha256"]:
                        install_blob(st, path, external["sha256"])
                        finished[name] = {external["path"]: external["sha256"]}
                        continue
                save(st, name, "deferred", 0, None, {"action": s.get("instruction", "resume with authorized assistance")})
                continue
            try:
                outputs = readme_size(st, name) if s.get("operation") == "readme-size" else execute(st, s, deps, row)
                if outputs is not None:
                    finished[name] = outputs
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                save(st, name, "failed", row["attempts"], row["key"], {"error": str(exc), "action": "repair input or tool"})
    return statuses(st)


def statuses(st):
    return [dict(r) | {"result": json.loads(r["result"] or "{}")} for r in
            st.db.execute("SELECT id,status,attempts,result FROM jobs ORDER BY rowid")]
