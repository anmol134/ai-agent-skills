"""Read only the documented Codex App Server skill and rate-limit methods."""
import json
import os
import queue
import subprocess
import threading
import time
from portability import executable


def request(method):
    if method not in ("skills/list", "account/rateLimits/read", "account/usage/read", "model/list"):
        raise ValueError("unsupported inspection")
    proc = subprocess.Popen([executable("codex"),"app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", start_new_session=os.name != "nt")
    messages = queue.Queue()
    def collect():
        for line in proc.stdout:
            messages.put(line)
        messages.put(None)
    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    def send(msg):
        proc.stdin.write(json.dumps(msg)+"\n")
        proc.stdin.flush()
    def receive(number):
        deadline = time.monotonic()+18
        while time.monotonic() < deadline:
            try:
                line = messages.get(timeout=max(.01,deadline-time.monotonic()))
            except queue.Empty:
                break
            if line is None:
                raise ValueError("app server closed the connection")
            msg = json.loads(line)
            if msg.get("id") == number:
                if "error" in msg:
                    raise ValueError("official method unavailable: "+str(msg["error"].get("code")))
                return msg["result"]
        raise ValueError("app server inspection timed out")
    try:
        send({"id":1,"method":"initialize","params":{"clientInfo":{"name":"aroce","version":"1.0"}}})
        receive(1)
        send({"method":"initialized"})
        msg = {"id":2,"method":method}
        if method == "skills/list":
            msg["params"] = {"cwds":[os.getcwd()],"forceReload":True}
        if method == "model/list":
            msg["params"] = {}
        send(msg)
        result = receive(2)
        if method == "model/list":
            models = list(result["data"])
            while result.get("nextCursor"):
                msg["id"] += 1
                msg["params"]["cursor"] = result["nextCursor"]
                send(msg)
                result = receive(msg["id"])
                models.extend(result["data"])
            return models
        if method == "skills/list":
            return [{"enabled":s.get("enabled"),"path":s.get("path"),"scope":s.get("scope")}
                    for group in result["data"] for s in group["skills"] if s["name"]=="ai-resource-optimizer"]
        if method == "account/usage/read":
            summary = result["summary"]
            return {key:summary.get(key) for key in ("lifetimeTokens","peakDailyTokens")}
        limit = result.get("rateLimits") or {}
        return {k:limit.get(k) for k in ("limitId","primary","secondary","rateLimitReachedType")}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        reader.join(timeout=1)
        proc.stdin.close()
        proc.stdout.close()
