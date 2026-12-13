"""Local read-only capability summary and opt-in usage snapshot projection."""
import json
import os
import platform
import shutil
import sqlite3
import subprocess
from pathlib import Path


def profile(root):
    tools = {name: bool(shutil.which(name)) for name in
             ("python3","node","git","rg","rtk","aider","codex","ffmpeg","nvidia-smi")}
    memory = None
    if platform.system() == "Linux":
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                memory = int(line.split()[1]) * 1024
                break
    elif platform.system() == "Darwin":
        result = subprocess.run(["/usr/bin/vm_stat"], capture_output=True, text=True, timeout=4)
        import re
        page = re.search(r"page size of (\d+) bytes", result.stdout)
        free = re.search(r"Pages free:\s+(\d+)", result.stdout)
        if page and free:
            memory = int(page[1])*int(free[1])
    integration_root = Path.home() / ".agents/skills"
    known_skills = {name:(integration_root/name/"SKILL.md").is_file() for name in
                    ("ai-resource-optimizer","graphify","agent-browser")}
    release = platform.release()
    managers = [name for name in ("winget","choco","scoop","brew","apt-get","dnf","pacman") if shutil.which(name)]
    return dict(os_version=release, package_managers=managers,
                wsl=platform.system()=="Linux" and "microsoft" in release.lower(), os=platform.system(), architecture=platform.machine(), logical_cpus=os.cpu_count(),
                available_memory_bytes=memory, memory_basis="free pages" if platform.system()=="Darwin" else ("MemAvailable" if platform.system()=="Linux" else None),
                disk_free_bytes=shutil.disk_usage(root).free, python=platform.python_version(),
                sqlite=sqlite3.sqlite_version, tools=tools, gpu_execution_verified=None,
                registered_skills=known_skills, metal_framework=Path("/System/Library/Frameworks/Metal.framework").is_dir())


def usage_snapshot(st, name):
    from evidence import source
    with source(st.root,name) as (stream, info):
        if info.st_size > 65536:
            raise ValueError("select one usage notification under 64 KiB")
        msg = json.loads(stream.read(65537))
    if not isinstance(msg,dict) or msg.get("method") != "thread/tokenUsage/updated":
        raise ValueError("expected thread/tokenUsage/updated")
    usage = msg["params"]["tokenUsage"]
    totals = usage["total"]
    fields = ("inputTokens","outputTokens","cachedInputTokens","reasoningOutputTokens","totalTokens")
    if any(type(totals[k]) != int or totals[k]<0 for k in fields):
        raise ValueError("invalid usage counters")
    window = usage.get("modelContextWindow")
    if window is not None and (type(window) != int or window<=0):
        raise ValueError("invalid model context window")
    return dict(source="user-supplied protocol snapshot", cumulative={k:totals[k] for k in fields},
                model_context_window=window, context_utilization=None, model_calls=None)
