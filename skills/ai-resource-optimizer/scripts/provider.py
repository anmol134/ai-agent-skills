"""Bounded, read-only inspection of the Codex App Server over JSONL."""
import json
import os
import queue
import subprocess
import threading
import time
from portability import executable

MAX_FRAME = 256 * 1024
MAX_OUTPUT = 8 * 1024 * 1024
MAX_FRAMES = 4096
MAX_PENDING = 8
MAX_PAGES = 16
MAX_MODELS = 2048
MAX_CURSOR = 512
INSPECTION_SECONDS = 18


class ProtocolError(ValueError):
    """The server did not complete a bounded, valid inspection."""


class _Transport:
    def __init__(self, proc, deadline):
        self.proc = proc
        self.deadline = deadline
        self.incoming = queue.Queue(MAX_PENDING)
        self.outgoing = queue.Queue(1)
        self.stop = threading.Event()

    def _remaining(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise ProtocolError("app server inspection timed out")
        return remaining

    def _put(self, channel, value):
        while not self.stop.is_set():
            try:
                channel.put(value, timeout=min(.05, self._remaining()))
                return
            except queue.Full:
                continue

    def _read(self):
        total = count = 0
        with self.proc.stdout as stream:
            try:
                while not self.stop.is_set():
                    self._remaining()
                    data = stream.readline(MAX_FRAME + 1)
                    if not data:
                        self._put(self.incoming, ProtocolError("app server closed the connection"))
                        return
                    total += len(data)
                    count += 1
                    if len(data) > MAX_FRAME or not data.endswith(b"\n"):
                        raise ProtocolError("invalid app server frame size or termination")
                    if total > MAX_OUTPUT or count > MAX_FRAMES:
                        raise ProtocolError("app server inspection output limit exceeded")
                    self._put(self.incoming, data)
            except OSError:
                self._report(ProtocolError("app server output pipe closed"))
            except ProtocolError as exc:
                self._report(exc)

    def _report(self, exc):
        try:
            self._put(self.incoming, exc)
        except ProtocolError:
            pass  # The caller's shared deadline has already expired.

    def _write(self):
        try:
            with self.proc.stdin as stream:
                while not self.stop.is_set():
                    try:
                        payload = self.outgoing.get(timeout=min(.05, self._remaining()))
                    except queue.Empty:
                        continue
                    if not self.stop.is_set():
                        stream.write(payload)
                        stream.flush()
        except (OSError, ProtocolError):
            self._report(ProtocolError("app server input pipe closed"))

    def start(self):
        for worker in (self._read, self._write):
            threading.Thread(target=worker, daemon=True).start()

    def send(self, document):
        payload = (json.dumps(document, separators=(",", ":")) + "\n").encode("utf-8")
        if len(payload) > MAX_FRAME:
            raise ProtocolError("app server request frame too large")
        self._put(self.outgoing, payload)

    def receive(self, expected_id):
        while not self.stop.is_set():
            try:
                data = self.incoming.get(timeout=self._remaining())
            except queue.Empty:
                raise ProtocolError("app server inspection timed out") from None
            self._remaining()
            if isinstance(data, ProtocolError):
                raise data
            try:
                document = json.loads(data.decode("utf-8"), parse_constant=_reject_constant)
            except (ValueError, RecursionError):
                raise ProtocolError("invalid app server JSON frame") from None
            if not isinstance(document, dict):
                raise ProtocolError("invalid app server message")
            if "id" not in document or "method" in document:
                continue  # Notifications and server requests cannot satisfy our RPC.
            if type(document["id"]) is not int or document["id"] != expected_id:
                raise ProtocolError("unexpected app server response ID")
            if "error" in document or not isinstance(document.get("result"), dict):
                raise ProtocolError("app server inspection method failed")
            return document["result"]
        raise ProtocolError("app server inspection stopped")

    def close(self):
        self.stop.set()
        # Workers own their pipes; closing a pipe here can block on its reader lock.
        if self.proc.poll() is None:
            self.proc.terminate()
        try:
            self.proc.wait(timeout=.5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            try:
                self.proc.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                raise ProtocolError("app server did not exit after termination") from None


def _reject_constant(_):
    raise ProtocolError("invalid JSON number")


def _object(value):
    if not isinstance(value, dict):
        raise ProtocolError("invalid app server result object")
    return value


def _objects(value):
    if not isinstance(value, list):
        raise ProtocolError("invalid app server result list")
    return [_object(row) for row in value]


def _models(io, result):
    all_models = []
    seen_cursors = set()
    for page in range(MAX_PAGES):
        rows = _objects(result.get("data"))
        if len(all_models) + len(rows) > MAX_MODELS:
            raise ProtocolError("app server model item limit exceeded")
        all_models.extend(rows)
        cursor = result.get("nextCursor")
        if cursor is None or cursor == "":
            return all_models
        if not isinstance(cursor, str) or len(cursor) > MAX_CURSOR or cursor in seen_cursors:
            raise ProtocolError("invalid app server model cursor")
        if page + 1 == MAX_PAGES:
            raise ProtocolError("app server pagination limit exceeded")
        seen_cursors.add(cursor)
        io.send({"id": page + 3, "method": "model/list", "params": {"cursor": cursor}})
        result = io.receive(page + 3)
    raise ProtocolError("app server pagination limit exceeded")


def request(method):
    if method not in ("skills/list", "account/rateLimits/read", "account/usage/read", "model/list"):
        raise ValueError("unsupported inspection")
    deadline = time.monotonic() + INSPECTION_SECONDS
    proc = subprocess.Popen([executable("codex"), "app-server"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            start_new_session=os.name != "nt")
    io = _Transport(proc, deadline)
    try:
        io.start()
        io.send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "aroce", "version": "1.0"}}})
        io.receive(1)
        io.send({"method": "initialized"})
        msg = {"id": 2, "method": method}
        if method == "skills/list":
            msg["params"] = {"cwds": [os.getcwd()], "forceReload": True}
        elif method == "model/list":
            msg["params"] = {}
        io.send(msg)
        result = io.receive(2)
        if method == "model/list":
            return _models(io, result)
        if method == "skills/list":
            return [{"enabled": s.get("enabled"), "path": s.get("path"), "scope": s.get("scope")}
                    for group in _objects(result.get("data")) for s in _objects(group.get("skills"))
                    if s.get("name") == "ai-resource-optimizer"]
        if method == "account/usage/read":
            summary = _object(result.get("summary"))
            return {key: summary.get(key) for key in ("lifetimeTokens", "peakDailyTokens")}
        limit = _object(result.get("rateLimits") or {})
        return {k: limit.get(k) for k in ("limitId", "primary", "secondary", "rateLimitReachedType")}
    finally:
        io.close()
