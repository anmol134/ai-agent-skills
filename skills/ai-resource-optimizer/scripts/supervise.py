"""Supervise local jobs with a fixed retained stdout/stderr budget."""
import os
import queue
import signal
import subprocess
import sys
import threading
import time

LOG_LIMIT = 1024 * 1024
CHUNK = 8192
LOG_LIMIT_EXIT = 125
CAPTURE_FAILURE_EXIT = 126
TRUNCATED = b"\nERROR: local job output limit exceeded; log truncated\n"
CAPTURE_FAILURE = b"\nERROR: local job output capture incomplete\n"
TIMEOUT = b"\nERROR: local job timeout\n"


def _read(stream, chunks, stop):
    def send(item):
        while not stop.is_set():
            try:
                chunks.put(item, timeout=.05)
                return
            except queue.Full:
                pass
    try:
        while not stop.is_set():
            data = stream.read(CHUNK)
            if not data:
                send(None)
                return
            send(data)
    except OSError:
        send(False)


def _write_all(fd, data):
    pending = memoryview(data)
    while pending:
        n = os.write(fd, pending)
        if not n:
            raise OSError("log sink made no progress")
        pending = pending[n:]


def _cleanup(child):
    try:
        if os.name == "nt":
            child.kill()
        else:
            os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    child.wait(timeout=2)


def _child_result(status):
    # Child codes cannot spoof reserved capture outcomes.
    if status in (LOG_LIMIT_EXIT,CAPTURE_FAILURE_EXIT):
        return 1, f"\nERROR: child exit {status}\n".encode()
    return status, b""


def _windows_pipe_probe(fd):
    import ctypes as c
    import msvcrt
    from ctypes import wintypes as w
    from windows_io import function
    peek = function("PeekNamedPipe", w.BOOL, w.HANDLE, w.LPVOID, w.DWORD,
                    c.POINTER(w.DWORD), c.POINTER(w.DWORD), c.POINTER(w.DWORD))
    handle = msvcrt.get_osfhandle(fd)

    def available():
        count = w.DWORD()
        if not peek(handle, None, 0, None, c.byref(count), None):
            err = c.get_last_error()
            if err in (109, 233):  # broken / disconnected pipe = EOF
                return None
            raise c.WinError(err)
        return count.value
    return available


def _capture_windows(child, read, available, write, deadline, remaining):
    # racy check order matters: poll the direct child, then inspect the pipe.
    # If the child has exited, its final writes must already be observable;
    # do not wait for EOF from another process holding a write handle.
    while True:
        status = child.poll()
        if status is None and time.monotonic() >= deadline:
            return 124, TIMEOUT
        pending = available()
        if pending is None or pending == 0:
            if status is not None:
                return _child_result(status)
            wait = max(0.0, min(.02,deadline-time.monotonic()))
            try:
                child.wait(timeout=wait)
            except subprocess.TimeoutExpired:
                pass
            continue
        chunk = read(min(CHUNK, pending, remaining + 1))
        if not chunk:
            return CAPTURE_FAILURE_EXIT, CAPTURE_FAILURE
        keep = chunk[:remaining]
        if keep:
            write(keep)
            remaining -= len(keep)
        if len(keep) < len(chunk):
            return LOG_LIMIT_EXIT, TRUNCATED


def _run_windows(child, timeout, output_limit, sink):
    outcome, note = CAPTURE_FAILURE_EXIT, CAPTURE_FAILURE
    try:
        fd = child.stdout.fileno()
        outcome, note = _capture_windows(
            child, lambda n: os.read(fd,n), _windows_pipe_probe(fd),
            lambda data: _write_all(sink,data), time.monotonic()+timeout, output_limit)
    except OSError:
        pass
    finally:
        try:
            _cleanup(child)
        except (OSError,subprocess.TimeoutExpired):
            outcome, note = CAPTURE_FAILURE_EXIT, CAPTURE_FAILURE
        child.stdout.close()
    try:
        if note:
            _write_all(sink,note)
    except OSError:
        return CAPTURE_FAILURE_EXIT
    return outcome

def run(child_args=None, timeout=None, output_limit=LOG_LIMIT):
    if child_args is None:
        child_args = sys.argv[2:]
        timeout = float(sys.argv[1])
    if type(output_limit) is not int or not 0 < output_limit <= LOG_LIMIT or not 0 < timeout <= 86400:
        raise ValueError("invalid supervisor budget")
    sink = sys.stdout.fileno()
    windows = os.name == "nt"
    if windows:
        import msvcrt
        from windows_job import contain_supervisor
        msvcrt.setmode(sink, os.O_BINARY)
        contain_supervisor()
    child = subprocess.Popen(child_args, start_new_session=os.name != "nt", stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
    if windows:
        return _run_windows(child, timeout, output_limit, sink)
    stop = threading.Event()
    chunks = queue.Queue(maxsize=4)
    thread = threading.Thread(target=_read,args=(child.stdout,chunks,stop),daemon=True)
    thread.start()
    deadline = time.monotonic() + timeout
    tail_deadline = None
    remaining = output_limit
    outcome, note = CAPTURE_FAILURE_EXIT, CAPTURE_FAILURE
    try:
        while True:
            now = time.monotonic()
            child_status = child.poll()
            if child_status is not None and tail_deadline is None:
                # Ordinary descendants in the same POSIX process group may
                # keep the pipe open after their parent returns.
                if os.name != "nt":
                    _cleanup(child)
                tail_deadline = now + 1
            if child_status is None and now >= deadline:
                outcome, note = 124, TIMEOUT
                break
            if tail_deadline is not None and now >= tail_deadline:
                break
            try:
                chunk = chunks.get(timeout=0.02)
            except queue.Empty:
                continue
            if chunk is None:
                if child_status is None:
                    try:
                        child_status = child.wait(timeout=max(0,deadline-time.monotonic()))
                    except subprocess.TimeoutExpired:
                        outcome, note = 124, TIMEOUT
                        break
                outcome, note = _child_result(child_status)
                break
            if chunk is False:
                break
            keep = chunk[:remaining]
            if keep:
                _write_all(sink, keep)
                remaining -= len(keep)
            if len(chunk) > len(keep):
                outcome, note = LOG_LIMIT_EXIT, TRUNCATED
                break
    except OSError:
        outcome, note = CAPTURE_FAILURE_EXIT, CAPTURE_FAILURE
    finally:
        stop.set()
        try:
            _cleanup(child)
        except (OSError,subprocess.TimeoutExpired):
            outcome, note = CAPTURE_FAILURE_EXIT, CAPTURE_FAILURE
        thread.join(timeout=.2)
        if not thread.is_alive():
            child.stdout.close()
    try:
        if note:
            _write_all(sink, note)
    except OSError:
        return CAPTURE_FAILURE_EXIT
    return outcome


if __name__ == "__main__":
    sys.exit(run())
