"""Windows PDF child memory enforcement; no third-party dependency."""
from __future__ import annotations


class WindowsParserJob:
    def __init__(self, pid: int, memory_bytes: int):
        import ctypes as c

        class Basic(c.Structure):
            _fields_ = [
                ("process_time", c.c_int64), ("job_time", c.c_int64), ("flags", c.c_uint32),
                ("min_working_set", c.c_size_t), ("max_working_set", c.c_size_t),
                ("active_processes", c.c_uint32), ("affinity", c.c_size_t),
                ("priority", c.c_uint32), ("scheduling", c.c_uint32),
            ]

        class Counters(c.Structure):
            _fields_ = [(name, c.c_uint64) for name in ("read_ops", "write_ops", "other_ops",
                                                       "read_bytes", "write_bytes", "other_bytes")]

        class Extended(c.Structure):
            _fields_ = [("basic", Basic), ("io", Counters), ("process_memory", c.c_size_t),
                        ("job_memory", c.c_size_t), ("peak_process_memory", c.c_size_t),
                        ("peak_job_memory", c.c_size_t)]

        kernel = c.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.argtypes = [c.c_void_p, c.c_wchar_p]
        kernel.CreateJobObjectW.restype = c.c_void_p
        kernel.SetInformationJobObject.argtypes = [c.c_void_p, c.c_int, c.c_void_p, c.c_uint32]
        kernel.SetInformationJobObject.restype = c.c_int
        kernel.OpenProcess.argtypes = [c.c_uint32, c.c_int, c.c_uint32]
        kernel.OpenProcess.restype = c.c_void_p
        kernel.AssignProcessToJobObject.argtypes = [c.c_void_p, c.c_void_p]
        kernel.AssignProcessToJobObject.restype = c.c_int
        kernel.CloseHandle.argtypes = [c.c_void_p]
        kernel.CloseHandle.restype = c.c_int
        self.kernel, self.handle = kernel, kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError("parser job creation failed")
        process = None
        try:
            limits = Extended()
            # Kill on close, per-process committed memory, one active process.
            limits.basic.flags = 0x2000 | 0x100 | 0x8
            limits.basic.active_processes = 1
            limits.process_memory = memory_bytes
            if not kernel.SetInformationJobObject(self.handle, 9, c.byref(limits), c.sizeof(limits)):
                raise OSError("parser memory enforcement failed")
            process = kernel.OpenProcess(0x100 | 0x1, False, pid)  # SET_QUOTA | TERMINATE
            if not process or not kernel.AssignProcessToJobObject(self.handle, process):
                raise OSError("parser job assignment failed")
        except Exception:
            self.close()
            raise
        finally:
            if process:
                kernel.CloseHandle(process)

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None
