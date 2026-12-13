"""Bound the supervisor and its descendants to one non-inheritable job handle."""
import ctypes as c
from ctypes import wintypes as w
from windows_io import function


class Limits(c.Structure):
    _fields_ = [("process_time", c.c_longlong), ("job_time", c.c_longlong), ("flags", w.DWORD),
                ("min_ws", c.c_size_t), ("max_ws", c.c_size_t), ("processes", w.DWORD),
                ("affinity", c.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD)]


class ExtendedLimits(c.Structure):
    _fields_ = [("basic", Limits), ("io_counters", c.c_ulonglong * 6),
                ("memory_fields", c.c_size_t * 4)]


def contain_supervisor():
    create = function("CreateJobObjectW", w.HANDLE, w.LPVOID, w.LPCWSTR)
    configure = function("SetInformationJobObject", w.BOOL, w.HANDLE, c.c_int, w.LPVOID, w.DWORD)
    assign = function("AssignProcessToJobObject", w.BOOL, w.HANDLE, w.HANDLE)
    current = function("GetCurrentProcess", w.HANDLE)
    job = create(None, None)
    if not job:
        raise c.WinError(c.get_last_error())
    limits = ExtendedLimits()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not configure(job, 9, c.byref(limits), c.sizeof(limits)) or not assign(job, current()):
        raise c.WinError(c.get_last_error())
    # Keep the sole handle until supervisor exit, including termination or timeout.
