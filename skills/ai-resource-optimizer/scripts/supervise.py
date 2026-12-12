"""Bound a single local process group even if its queue worker disappears."""
import os
import signal
import subprocess
import sys


def run():
    child = subprocess.Popen(sys.argv[2:], start_new_session=True, stdin=subprocess.DEVNULL)
    try:
        return child.wait(timeout=float(sys.argv[1]))
    except subprocess.TimeoutExpired:
        print("ERROR: local job timeout", file=sys.stderr, flush=True)
        return 124
    finally:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()


if __name__ == "__main__":
    sys.exit(run())
