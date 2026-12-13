"""Windows-only, handle-based evidence reads on local drives."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import ExitStack, contextmanager
import msvcrt
import os
import stat

kernel = c.WinDLL("kernel32", use_last_error=True)


def function(name, result, *args):
    fn = getattr(kernel, name)
    fn.argtypes = args
    fn.restype = result
    return fn


open_handle = function("CreateFileW", w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                       w.DWORD, w.DWORD, w.HANDLE)
close = function("CloseHandle", w.BOOL, w.HANDLE)
get_info = function("GetFileInformationByHandleEx", w.BOOL, w.HANDLE, c.c_int, w.LPVOID, w.DWORD)


class Basic(c.Structure):
    _fields_ = [(key, c.c_longlong) for key in ("creation", "access", "write", "change")] + [("attributes", w.DWORD)]


def basic(handle):
    info = Basic()
    if not get_info(handle, 0, c.byref(info), c.sizeof(info)):
        raise c.WinError(c.get_last_error())
    return info


def change_time(stream):
    return basic(msvcrt.get_osfhandle(stream.fileno())).change * 100


@contextmanager
def source(root, path):
    if root.drive.startswith("\\\\"):
        raise ValueError("secure evidence reads require a local drive")
    target = root / path
    with ExitStack() as stack:
        # Keep each inspected ancestor pinned against replacement and reparse edits.
        for item in [*reversed(target.parents), target]:
            directory = item != target
            access = 0x80 if directory else 0x80000000  # attributes / GENERIC_READ
            flags = 0x00200000 | 0x02000000  # OPEN_REPARSE_POINT | BACKUP_SEMANTICS
            handle = open_handle(str(item), access, 1, None, 3, flags, None)
            if handle == w.HANDLE(-1).value:
                raise c.WinError(c.get_last_error())
            with ExitStack() as pending:
                pending.callback(close, handle)
                attrs = basic(handle).attributes
                if attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT or bool(attrs & stat.FILE_ATTRIBUTE_DIRECTORY) != directory:
                    raise ValueError("unexpected file type or Windows reparse point")
                if directory:
                    stack.enter_context(pending.pop_all())
                else:
                    fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
                    pending.pop_all()  # fd now owns handle
                    stream = stack.enter_context(os.fdopen(fd, "rb"))
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not info.st_ino or info.st_nlink != 1:
            raise ValueError("expected identifiable, singly linked regular file")
        yield stream, info
