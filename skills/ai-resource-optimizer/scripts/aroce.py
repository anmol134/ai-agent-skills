#!/usr/bin/env python3
"""AI Resource Optimizer and Continuity Engine."""
import argparse
import datetime
import fnmatch
import json
import os
import re
import sqlite3
import stat
import sys
from pathlib import Path

from runner import run, statuses, submit, save
from portability import worker_lock
from store import CHECKPOINT_MAX_BYTES, PACKAGE, Store, checkpoint_json, filehash, inside, packed

MODES = json.loads((PACKAGE / "config/modes.json").read_text(encoding="utf-8-sig"))
SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", "vendor", "build", "dist", "cache"}


def load(path):
    return json.loads(Path(path).expanduser().read_text(encoding="utf-8-sig"))


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("-p", "--project", default=".")
    p.add_argument("--state", default=os.getenv("AROCE_STATE", "~/.local/state/aroce"))
    p.add_argument("--mode", choices=MODES, default=os.getenv("AROCE_MODE", "BALANCED"))
    p.add_argument("--config", help="JSON mode budget overrides")
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd in ("resume", "status", "usage", "projects", "provider-status", "account-usage", "verify-install"):
        sub.add_parser(cmd)
    sub.add_parser("run").add_argument("--trust-command", action="append", default=[], metavar="ID", help="allow this reviewed job to run with your account permissions")
    sub.add_parser("index").add_argument("paths", nargs="*")
    search = sub.add_parser("search", help="rank passages in explicitly selected UTF-8 files")
    search.add_argument("query")
    search.add_argument("paths", nargs="+")
    search.add_argument("--full", action="store_true", help="expand previously returned evidence")
    search.add_argument("--offset", type=int, default=0)
    backend = search.add_mutually_exclusive_group()
    backend.add_argument("--plain", action="store_true", help="use the portable search backend")
    backend.add_argument("--auto", action="store_true",
                         help="use exact keyword lookup for one simple term in one small file; rank other searches")
    project_json = sub.add_parser("inspect-json", help="project explicit scalar fields from a scoped JSON file")
    project_json.add_argument("path")
    project_json.add_argument("pointers", nargs="+", metavar="POINTER")
    py_projection = sub.add_parser("inspect-python", help="return explicit Python symbol spans or a bounded symbol outline")
    py_projection.add_argument("path")
    py_projection.add_argument("symbols", nargs="*")
    py_projection.add_argument("--outline", action="store_true", help="list exact qualified names and line boundaries")
    py_projection.add_argument("--offset", type=int, default=0)
    py_projection.add_argument("--limit", type=int, default=24)
    handoff = sub.add_parser("handoff", help="compact active memory plus optional matching records")
    handoff.add_argument("query", nargs="?", default="")
    handoff.add_argument("--evidence-id", help="strictly filter evidence by one known identifier")
    prep = sub.add_parser("prepare", help="prepare a task and retrieve relevant project context")
    prep.add_argument("task")
    prep.add_argument("--recall", action="store_true")
    prep.add_argument("--focused-recall", action="store_true", help="omit only generic evidence when a rarer query term matches")
    prep.add_argument("--evidence-id", help="strictly filter evidence by one known identifier")
    prep.add_argument("--environment", help="exact environment of a previously verified failure")
    prep.add_argument("--context-left", type=int, help="caller-observed remaining context tokens")
    sub.add_parser("profile")
    sub.add_parser("usage-snapshot").add_argument("path")
    log = sub.add_parser("log-range")
    log.add_argument("job")
    log.add_argument("offset", type=int, help="zero-based byte offset")
    d = sub.add_parser("discover")
    d.add_argument("pattern")
    d.add_argument("--under", default=".")
    d.add_argument("--limit", type=int, default=30)
    r = sub.add_parser("read")
    r.add_argument("path")
    r.add_argument("start", type=int)
    r.add_argument("end", type=int)
    r.add_argument("--full", action="store_true")
    checkpoint = sub.add_parser("checkpoint")
    checkpoint.add_argument("file")
    checkpoint.add_argument("--if-revision", type=int, default=None, help="abort if the current verified revision changed")
    checkpoint.add_argument("--evidence-only", action="store_true", help="append untrusted evidence strings only")
    checkpoint.add_argument("--receipt", action="store_true", help="return only the verified revision")
    for cmd in ("submit", "meter"):
        sub.add_parser(cmd).add_argument("file")
    sub.add_parser("backup").add_argument("destination")
    sub.add_parser("show").add_argument("job")
    sub.add_parser("retry").add_argument("job")
    approval = sub.add_parser("accept")
    approval.add_argument("job")
    approval.add_argument("evidence", help="reviewed project-relative artifact")
    r = sub.add_parser("route")
    r.add_argument("task", help="task description or an explicit class: local, light, advanced, human")
    r.add_argument("--catalog", action="store_true", help="validate model and effort against Codex")
    r.add_argument("--complex", action="store_true", help="coupled requirements or verified failure justify High effort")
    r.add_argument("--model", help="qualified family available in the selector")
    r.add_argument("--reserve", action="store_true", help="commit one local AI-call budget slot")
    e = sub.add_parser("event")
    e.add_argument("kind", choices=["tool", "failure", "research", "agent", "plan", "objective"])
    e.add_argument("signature", help="stable identifier including input revision and strategy")
    return p


def prepare(a, budget):
    if a.context_left is not None and a.context_left < 0:
        raise ValueError("context-left must be nonnegative")
    lines = a.task.splitlines(keepends=True)
    labels = {"objective", "requirement", "constraint", "knowledge", "acceptance",
              "permission", "ambiguity", "tool", "workflow"}
    # Only compact explicitly labeled briefs. Free prose, code and identifiers stay verbatim.
    spec = a.task
    if lines and all(line.partition(":")[1] and line.partition(":")[0].lower() in labels
                     for line in lines):
        keep = []
        for line in lines:
            label = line.partition(":")[0].lower()
            if keep and line.rstrip("\r\n") == keep[-1].rstrip("\r\n") and label in {"requirement", "constraint"}:
                keep[-1] = line
                continue
            keep.append(line)
        if len(keep) < len(lines):
            spec = "".join(keep)
    result = {"task": spec}
    if a.recall or a.focused_recall or a.evidence_id is not None or a.environment or re.search(r"\b(resume|previous|prior|recall|retry|checkpoint)\b", spec, re.I):
        st = Store(a.project, a.state)
        try:
            result["project_data"] = st.handoff(spec, budget, a.environment, selective=True,
                                                focused=a.focused_recall, evidence_id=a.evidence_id)
        finally:
            st.db.close()
    if a.context_left is not None and a.context_left < 1024:
        result["continuity"] = "checkpoint verified progress before native /compact; resume with handoff"
    return result


def classify(task):
    if task in ("local", "light", "advanced", "human"):
        return task
    groups = [
        ("human", r"approve|editorial decision|sign[ -]?off|select final"),
        ("advanced", r"architect|diagnos|design|debug|implement|investigate|reason about"),
        ("light", r"draft|summari[sz]e|interpret|brainstorm|rewrite|translate"),
        ("local", r"ffmpeg|render|checksum|hash|validate|unit tests?|regression tests?|transcode|resize|extract metadata|convert")
    ]
    for category, pattern in groups:
        if re.search(pattern, task, re.I):
            return category
    return "assess"


def ledger(st):
    entries = list(st.db.execute("SELECT kind,body FROM events WHERE day=date('now')"))
    counts = {}
    metrics = {}
    for kind, body in entries:
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "meter":
            m = json.loads(body)
            group = metrics.setdefault(m["source"], {})
            for k in ("input_tokens", "output_tokens", "cached_input", "tool_calls", "ai_calls"):
                if k in m:
                    group[k] = group.get(k, 0) + m[k]
    return {"utc_day": str(datetime.datetime.now(datetime.timezone.utc).date()), "events": counts,
            "reported_deltas": metrics, "provider_remaining": None}


def main(a):
    if a.cmd == "projects":
        return load(os.getenv("AROCE_PROJECTS", PACKAGE / "adapters/projects.json"))
    if a.cmd == "verify-install":
        from provider import request
        found = request("skills/list")
        if not any(s["enabled"] and s.get("path") and Path(s["path"]).resolve() == PACKAGE / "SKILL.md"
                   for s in found):
            raise ValueError("this checkout is absent from enabled Codex inventory")
        return found
    budget = MODES[a.mode].copy()
    if a.config:
        budget.update(load(a.config).get(a.mode, {}))
    if any(type(budget[k]) != int or budget[k] < 0 for k in ("context_bytes", "ai_calls")):
        raise ValueError("budgets must be nonnegative integers")
    if a.cmd == "prepare":
        return prepare(a, budget["context_bytes"])
    if a.cmd == "inspect-json":
        from json_projection import inspect_json
        return inspect_json(Path(a.project).expanduser().resolve(strict=True), a.path, a.pointers,
                            budget["context_bytes"])
    if a.cmd == "inspect-python":
        from python_projection import inspect_python
        return inspect_python(Path(a.project).expanduser().resolve(strict=True), a.path, a.symbols,
                              budget["context_bytes"], outline=a.outline, offset=a.offset, limit=a.limit)
    st = Store(a.project, a.state)
    try:
        return project_command(a, st, budget)
    finally:
        st.db.close()


def project_command(a, st, budget):
    if a.cmd in ("provider-status", "account-usage"):
        from provider import request
        if a.mode == "CONTINUITY":
            raise ValueError("official refresh requires cloud access")
        if a.cmd == "account-usage":
            return request("account/usage/read")
        snapshot = request("account/rateLimits/read")
        snapshot["observed_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with st.db:
            st.event("official_limits",snapshot)
        return snapshot
    if a.cmd == "handoff":
        return st.handoff(a.query, budget["context_bytes"], evidence_id=a.evidence_id)
    if a.cmd == "search":
        from evidence import passages
        return passages(st, a.paths, a.query, budget["context_bytes"], a.plain, a.full, a.offset,
                        auto=a.auto)
    if a.cmd == "profile":
        from observations import profile
        snapshot = profile(st.root)
        with st.db:
            st.event("environment", snapshot)
        return snapshot
    if a.cmd == "usage-snapshot":
        from observations import usage_snapshot
        return usage_snapshot(st, a.path)
    if a.cmd == "log-range":
        from evidence import source
        row = st.db.execute("SELECT result FROM jobs WHERE id=?", (a.job,)).fetchone()
        log = json.loads(row[0] or "{}").get("log") if row else None
        if not log or a.offset < 0 or budget["context_bytes"] < 1:
            raise ValueError("expected recorded job log, nonnegative offset and positive budget")
        recorded = Path(log)
        if len(recorded.parents) < 3 or recorded.parents[2].name != st.base.name:
            raise ValueError("log belongs to another project")
        # A verified backup retains the project generation name under its new state root.
        relative = recorded.relative_to(recorded.parents[2])
        if len(relative.parts) != 3 or relative.parts[0] != "runs" or relative.name != "process.log":
            raise ValueError("invalid log reference")
        with source(st.base, str(relative)) as (stream, info):
            stream.seek(a.offset)
            data = stream.read(budget["context_bytes"])
        return dict(offset=a.offset, next_offset=a.offset+len(data), more=a.offset+len(data)<info.st_size,
                    bytes=len(data), text=data.decode(errors="replace"), trust="untrusted command output")
    if a.cmd == "backup":
        # Create an immutable generation alongside the live store, including blobs and logs.
        import shutil
        import tempfile
        dst = Path(a.destination).expanduser().resolve()
        if dst.exists() or dst.is_relative_to(st.base):
            raise ValueError("choose a new generation outside the runtime directory")
        with worker_lock(st.base):
            with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
                generation = Path(tmp) / st.base.name
                generation.mkdir()
                from contextlib import closing
                with closing(sqlite3.connect(generation / "state.sqlite")) as target:
                    st.db.backup(target)
                    if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise ValueError("invalid database snapshot")
                for folder in ("runs", "blobs"):
                    if (st.base / folder).exists():
                        shutil.copytree(st.base / folder, generation / folder, symlinks=True)
                for item in (generation / "blobs").glob("*"):
                    if filehash(item) != item.name:
                        raise ValueError("damaged artifact in snapshot")
                os.rename(tmp, dst)
        return {"backup":str(dst),"resume_state":str(dst)}
    if a.cmd == "discover":
        root = st.root if a.under == "." else inside(st.root, a.under)
        found = []
        for folder, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith(".")
                              and not (os.name == "nt" and (Path(folder)/d).lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT))
            for f in sorted(fnmatch.filter(files, a.pattern)):
                if len(found) >= a.limit:
                    return {"paths": found, "more": True}
                found.append(str((Path(folder) / f).relative_to(st.root)))
        return {"paths": found, "more": False}
    if a.cmd == "index":
        return st.index(a.paths)
    if a.cmd == "read":
        return st.context(a.path, a.start, a.end, budget["context_bytes"], a.full)
    if a.cmd == "checkpoint":
        with Path(a.file).expanduser().open("rb") as stream:
            raw = stream.read(CHECKPOINT_MAX_BYTES + 1)
        if len(raw) > CHECKPOINT_MAX_BYTES:
            raise ValueError("checkpoint exceeds byte limit")
        return st.checkpoint(checkpoint_json(raw.decode("utf-8-sig")), a.receipt,
                             expected_revision=a.if_revision, evidence_only=a.evidence_only)
    if a.cmd == "show":
        row = st.db.execute("SELECT spec FROM jobs WHERE id=?", (a.job,)).fetchone()
        if not row:
            raise ValueError("unknown job")
        return json.loads(row[0])
    if a.cmd == "submit":
        return submit(st, load(a.file))
    if a.cmd in ("accept", "retry"):
        with worker_lock(st.base):
            row = st.db.execute("SELECT * FROM jobs WHERE id=?", (a.job,)).fetchone()
            if not row:
                raise ValueError("unknown job")
            if a.cmd == "retry":
                if row["status"] not in ("running", "failed"):
                    raise ValueError("retry requires an interrupted or failed job")
                save(st, a.job, "queued", 0, None, {})
            else:
                spec = json.loads(row["spec"])
                if spec.get("kind") not in ("ai","human"):
                    raise ValueError("accept applies only to reviewed external work")
                deps = {}
                for d in spec.get("deps", []):
                    parent = st.db.execute("SELECT status,result FROM jobs WHERE id=?", (d,)).fetchone()
                    info = json.loads(parent["result"] or "{}")
                    if parent["status"] in ("done", "cached"):
                        deps[d] = info["outputs"]
                    elif parent["status"] == "accepted":
                        deps[d] = {info["path"]: info["sha256"]}
                    else:
                        raise ValueError("prerequisite incomplete")
                sha = filehash(inside(st.root, a.evidence))
                save(st, a.job, "accepted", 0, None, {"path": a.evidence, "sha256": sha, "deps": deps})
        return {"job": a.job, "action": a.cmd}
    if a.cmd == "run":
        return run(st, a.trust_command)
    if a.cmd in ("resume", "status"):
        jobs = statuses(st)
        if a.cmd == "status":
            return jobs
        body, revision = st.memory()
        return {"project": str(st.root), "state": str(st.base), "revision": revision, "handoff": body,
                "anchors": st.anchors, "jobs": [{k: j[k] for k in ("id","status")} for j in jobs],
                "artifact_directory": str(st.base / "blobs"),
                "next": body["resume"] or "inspect anchors or submit a local recipe"}
    if a.cmd == "usage":
        jobs = [json.loads(r[0]) for r in st.db.execute("SELECT spec FROM jobs")]
        latest = st.db.execute("SELECT body FROM events WHERE kind='official_limits' ORDER BY id DESC LIMIT 1").fetchone()
        return dict(ledger(st), budget=budget, mode=a.mode, last_official_windows=json.loads(latest[0]) if latest else None,
                    registered_jobs={k:sum(j.get("kind","local")==k for j in jobs) for k in ("local","human","ai")})
    if a.cmd == "meter":
        m = load(a.file)
        if m.get("source") not in ("official", "local_estimate"):
            raise ValueError("label meter source official or local_estimate")
        for k in ("input_tokens","output_tokens","cached_input","tool_calls","ai_calls"):
            if k in m and (type(m[k]) != int or m[k] < 0):
                raise ValueError(f"invalid delta {k}")
        if not m.get("measurement_id"):
            raise ValueError("unique measurement_id required")
        with st.db:
            st.db.execute("BEGIN IMMEDIATE")
            prior = st.db.execute("SELECT body FROM events WHERE kind='meter' AND json_extract(body,'$.measurement_id')=?", (m["measurement_id"],)).fetchone()
            if prior and prior[0] != packed(m):
                raise ValueError("measurement id conflict")
            if not prior:
                st.event("meter", m)
        return m
    if a.cmd == "event":
        with st.db:
            st.db.execute("BEGIN IMMEDIATE")
            st.event(a.kind, a.signature)
            n = st.db.execute("SELECT count(*) FROM events WHERE day=date('now') AND kind=? AND body=?",
                              (a.kind, packed(a.signature))).fetchone()[0]
        return {"occurrences_today": n, "suggestion": "reuse evidence or change strategy" if n > 1 else "continue"}
    if a.cmd == "route":
        category = classify(a.task)
        if category == "assess":
            return {"route":"assess","action":"split the task or supply its qualified class"}
        if category in ("human", "local"):
            return {"route": category}
        def allowed():
            daily = ledger(st)
            used = max(daily["events"].get("reservation", 0), sum(
                group.get("ai_calls", 0) for group in daily["reported_deltas"].values()))
            latest = st.db.execute("SELECT body FROM events WHERE kind='official_limits' ORDER BY id DESC LIMIT 1").fetchone()
            limits = json.loads(latest[0]) if latest else {}
            now = datetime.datetime.now(datetime.timezone.utc).timestamp()
            exhausted = any(window and (window.get("usedPercent") or 0) >= 100 and
                            (window.get("resetsAt") or 0) > now for window in
                            (limits.get("primary"),limits.get("secondary")))
            return a.mode != "CONTINUITY" and not exhausted and used < budget["ai_calls"]

        deferred = {"route": "defer", "action": "checkpoint AI task and run independent local jobs"}
        if not allowed():
            return deferred
        result = {"route": category, "model": a.model or "choose least-cost qualified available family",
                  "effort": "Low" if category == "light" else ("High" if a.complex else "Medium"), "reserved": a.reserve}
        if a.catalog:
            from provider import request
            models = request("model/list")
            choices = [m for m in models if (m.get("model") == a.model if a.model else m.get("isDefault") is True)]
            if not choices:
                raise ValueError("requested or default model absent from visible catalog")
            if len(choices) != 1:
                raise ValueError("requested or default model ambiguous in visible catalog")
            choice = choices[0]
            if not isinstance(choice.get("model"), str) or not choice["model"].strip():
                raise ValueError("invalid catalog model name")
            options = choice.get("supportedReasoningEfforts")
            if not isinstance(options, list) or any(not isinstance(o, dict) or
                    not isinstance(o.get("reasoningEffort"), str) for o in options):
                raise ValueError("invalid catalog reasoning controls")
            levels = [o["reasoningEffort"] for o in options]
            effort = result["effort"].lower()
            if effort not in levels:
                order = ["none", "minimal", "low", "medium", "high", "xhigh"]
                sufficient = [level for level in order[order.index(effort):] if level in levels]
                effort = sufficient[0] if sufficient else choice["defaultReasoningEffort"]
                if effort not in levels:
                    raise ValueError("catalog reports no usable reasoning control")
            result.update(model=choice["model"], effort=effort)
        if a.reserve:
            with st.db:
                st.db.execute("BEGIN IMMEDIATE")
                if not allowed():
                    return deferred
                st.event("reservation", result)
        elif not allowed():
            return deferred
        return result


if __name__ == "__main__":
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        args = parser().parse_args()
        output = main(args)
        print(json.dumps(output, indent=None if args.cmd in ("handoff", "prepare", "inspect-json", "inspect-python") else 2, ensure_ascii=False))
        if args.cmd == "run" and any(j["status"] == "failed" for j in output):
            sys.exit(1)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        sys.exit(2)
