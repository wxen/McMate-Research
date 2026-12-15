"""当前解释器的峰值内存检查，不查询其他进程。"""
import sys

MIB = 1024*1024


def peak_bytes():
    if sys.platform == "win32":
        import ctypes as ct

        class Stats(ct.Structure):
            _fields_ = [("size", ct.c_uint32), ("faults", ct.c_uint32),
                        ("counters", ct.c_size_t*8)]

        win = ct.WinDLL("kernel32", use_last_error=True)
        win.GetCurrentProcess.argtypes = ()
        win.GetCurrentProcess.restype = ct.c_void_p
        query = win.K32GetProcessMemoryInfo
        query.argtypes = (ct.c_void_p, ct.POINTER(Stats), ct.c_uint32)
        query.restype = ct.c_int
        s = Stats()
        s.size = ct.sizeof(Stats)
        if not query(win.GetCurrentProcess(), ct.byref(s), s.size):
            raise RuntimeError("无法取得进程内存计数")
        # PROCESS_MEMORY_COUNTERS 的 PeakWorkingSetSize 和 PeakPagefileUsage。
        return max(s.counters[0], s.counters[7])
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        import resource
        count = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return count if sys.platform == "darwin" else count*1024
    raise RuntimeError("该平台没有已适配的峰值内存计量")


def guard():
    value = peak_bytes()
    if not 0 < value < 80*MIB:
        raise RuntimeError("进程峰值内存无法确认或达到 80 MiB 停止线")
    return value
