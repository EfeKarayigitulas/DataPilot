"""Child-process runner for model-generated code.

Started by ``datapilot.executor`` as ``python -I _runner.py <workdir> <data_file> <timeout>``.
It is intentionally standalone (no imports from the datapilot package) so it can run
in isolated mode. It applies OS resource limits, blocks the network, restricts builtins
and imports, executes the code and writes a JSON result plus figure PNGs into <workdir>.
"""
import builtins
import contextlib
import io
import json
import os
import sys
import traceback

ALLOWED_IMPORTS = {
    "pandas", "numpy", "matplotlib", "math", "statistics", "datetime", "re",
    "collections", "itertools", "json", "calendar", "functools", "decimal",
    "fractions", "string", "random", "scipy",
}

SAFE_BUILTINS = [
    "abs", "all", "any", "bin", "bool", "bytearray", "bytes", "callable", "chr",
    "complex", "dict", "divmod", "enumerate", "filter", "float", "format",
    "frozenset", "hash", "hex", "int", "isinstance", "issubclass", "iter", "len",
    "list", "map", "max", "min", "next", "oct", "ord", "pow", "print", "range",
    "repr", "reversed", "round", "set", "slice", "sorted", "str", "sum", "tuple",
    "type", "zip", "object", "property", "staticmethod", "classmethod", "super",
    "Exception", "ValueError", "KeyError", "TypeError", "IndexError", "AttributeError",
    "ZeroDivisionError", "ArithmeticError", "StopIteration", "RuntimeError",
    "NotImplementedError", "AssertionError", "OverflowError", "LookupError",
    "True", "False", "None",
]

MAX_STDOUT = 4000
MAX_ROWS = 100
MAX_ITEMS = 200
MAX_FIGURES = 5


MEMORY_LIMIT = 3 * 1024 ** 3
_JOB_HANDLE = None  # keep the Windows job object alive for the lifetime of the process


def _windows_job_limits(timeout: int) -> None:
    """Windows has no `resource` module: put this process in a job object with
    a memory cap, a CPU-time cap and a one-process limit (no child processes)."""
    global _JOB_HANDLE
    import ctypes
    from ctypes import wintypes

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class BASIC_LIMITS(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class EXTENDED_LIMITS(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC_LIMITS), ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]

    job = k32.CreateJobObjectW(None, None)
    if not job:
        return
    info = EXTENDED_LIMITS()
    info.BasicLimitInformation.LimitFlags = 0x100 | 0x2 | 0x8 | 0x2000  # memory | cpu time | process count | kill on close
    info.BasicLimitInformation.PerProcessUserTimeLimit = int(timeout * 10_000_000)  # 100 ns units
    info.BasicLimitInformation.ActiveProcessLimit = 1
    info.ProcessMemoryLimit = MEMORY_LIMIT
    if k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) and \
            k32.AssignProcessToJobObject(job, k32.GetCurrentProcess()):
        _JOB_HANDLE = job


def apply_limits(timeout: int) -> None:
    if sys.platform == "win32":
        try:
            _windows_job_limits(timeout)
        except Exception:
            pass  # the parent's wall-clock timeout still applies
        return
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (timeout, timeout + 2))
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
        fifty_mb = 50 * 1024 ** 2
        resource.setrlimit(resource.RLIMIT_FSIZE, (fifty_mb, fifty_mb))
    except Exception:
        pass  # limits unavailable: the parent's wall-clock timeout still applies


def block_network() -> None:
    import socket

    def _blocked(*a, **k):
        raise PermissionError("Network access is disabled in the DataPilot sandbox")

    socket.socket = _blocked
    socket.create_connection = _blocked
    socket.getaddrinfo = _blocked
    socket.gethostbyname = _blocked


def load_table(path: str):
    import pandas as pd
    low = path.lower()
    if low.endswith((".xlsx", ".xlsm", ".xls")):
        return pd.read_excel(path)
    if low.endswith(".tsv"):
        return pd.read_csv(path, sep="\t")
    return pd.read_csv(path)


def ser(v, depth=0):
    """Convert results to JSON-safe structures."""
    import datetime
    import numpy as np
    import pandas as pd

    if depth > 6:
        return str(v)
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        if f != f:
            return None
        if f in (float("inf"), float("-inf")):
            return str(f)
        return f
    if isinstance(v, (pd.Timestamp, datetime.date, datetime.datetime, pd.Period, pd.Timedelta)):
        return str(v)
    if isinstance(v, pd.Series):
        s = v.head(MAX_ITEMS)
        return {"__series__": True, "name": None if v.name is None else str(v.name),
                "index": [ser(i, depth + 1) for i in s.index],
                "values": [ser(x, depth + 1) for x in s.values], "length": int(len(v))}
    if isinstance(v, pd.DataFrame):
        d = v.head(MAX_ROWS)
        return {"__dataframe__": True, "columns": [str(c) for c in d.columns],
                "rows": [[ser(x, depth + 1) for x in row] for row in d.itertuples(index=False)],
                "shape": [int(v.shape[0]), int(v.shape[1])]}
    if isinstance(v, dict):
        return {str(k): ser(x, depth + 1) for k, x in list(v.items())[:MAX_ITEMS]}
    if isinstance(v, (list, tuple, set, frozenset, pd.Index, np.ndarray)):
        return [ser(x, depth + 1) for x in list(v)[:MAX_ITEMS]]
    return str(v)


def main() -> None:
    workdir, data_file, timeout = sys.argv[1], sys.argv[2], int(sys.argv[3])
    out_path = os.path.join(workdir, "out.json")
    out = {"ok": False, "stdout": "", "result": None, "error": None, "figures": []}

    apply_limits(timeout)
    os.environ["MPLBACKEND"] = "Agg"
    os.environ["MPLCONFIGDIR"] = workdir
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    import warnings
    warnings.filterwarnings("ignore")

    try:
        df = load_table(data_file)
    except Exception as e:  # trusted loader failed
        out["error"] = f"Could not load dataset: {type(e).__name__}: {e}"
        json.dump(out, open(out_path, "w"))
        return

    block_network()
    real_import = builtins.__import__

    def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
        root = name.split(".")[0]
        if level != 0 or root not in ALLOWED_IMPORTS:
            raise ImportError(f"Import of '{name}' is not allowed in the sandbox")
        return real_import(name, globals, locals, fromlist, level)

    safe = {n: getattr(builtins, n) for n in SAFE_BUILTINS if hasattr(builtins, n)}
    safe["__import__"] = safe_import
    safe["__build_class__"] = builtins.__build_class__
    safe["__name__"] = "__main__"

    code = open(os.path.join(workdir, "code.py"), encoding="utf-8").read()
    ns = {"__builtins__": safe, "__name__": "__main__", "df": df, "pd": pd, "np": np, "plt": plt}

    buf = io.StringIO()
    try:
        compiled = compile(code, "<agent_code>", "exec")
        with contextlib.redirect_stdout(buf):
            exec(compiled, ns)  # noqa: S102 - sandboxed on purpose
        out["ok"] = True
    except BaseException as e:  # includes SyntaxError, SystemExit
        frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename == "<agent_code>"]
        where = ""
        if frames:
            f = frames[-1]
            lines = code.splitlines()
            src = lines[f.lineno - 1].strip() if f.lineno and f.lineno <= len(lines) else ""
            where = f" (line {f.lineno}: `{src}`)"
        if isinstance(e, SyntaxError):
            where = f" (line {e.lineno})"
        out["error"] = f"{type(e).__name__}: {e}{where}"[:1500]

    out["stdout"] = buf.getvalue()[:MAX_STDOUT]
    if out["ok"]:
        try:
            out["result"] = ser(ns.get("result"))
        except Exception as e:
            out["result"] = str(ns.get("result"))
        try:
            for i, num in enumerate(plt.get_fignums()[:MAX_FIGURES]):
                p = os.path.join(workdir, f"fig_{i}.png")
                plt.figure(num).savefig(p, dpi=120, bbox_inches="tight")
                out["figures"].append(f"fig_{i}.png")
        except Exception:
            pass
    json.dump(out, open(out_path, "w"))


if __name__ == "__main__":
    main()
