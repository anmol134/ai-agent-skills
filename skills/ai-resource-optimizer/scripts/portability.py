"""Platform boundaries shared by the CLI and its worker."""
import os
import re
import shutil
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath


def relative_file(name):
    path = Path(name)
    if path.anchor or not path.parts or ".." in path.parts:
        raise ValueError("expected a project-relative path")
    if os.name == "nt":
        windows_relative(name)
    return path


def windows_relative(name):
    path = PureWindowsPath(name)
    if path.anchor or not path.parts:
        raise ValueError("expected relative Windows path")
    for part in path.parts:
        if (part.endswith((" ", ".")) or re.fullmatch(r"(?i:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])", part.split(".")[0].rstrip(" "))
                or re.search(r'[<>:"|?*\x00-\x1f]', part)):
            raise ValueError("ambiguous or reserved Windows path")
    return path


def executable(name):
    if os.name != "nt":
        found = shutil.which(name)
    else:
        # Never consult the working directory or invoke a file association.
        program = Path(name)
        if program.suffix and program.suffix.lower() != ".exe":
            raise ValueError("Windows requires an explicit native executable")
        if not program.suffix:
            program = program.with_suffix(".exe")
        if program.is_absolute():
            choices = [program]
        elif len(program.parts) == 1 and not program.anchor:
            choices = [Path(d)/program for d in os.get_exec_path() if Path(d).is_absolute()]
        else:
            raise ValueError("use an absolute executable or a name on PATH")
        found = next((str(p) for p in choices if p.is_file()), None)
    if not found:
        raise ValueError(f"tool unavailable: {name}")
    return found


@contextmanager
def worker_lock(base):
    with (base/"worker.lock").open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
