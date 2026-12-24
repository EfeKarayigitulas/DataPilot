"""Restricted execution of model-generated Python code.

Defense in depth (best effort, NOT a hardened security boundary):
1. Static AST check: import allow-list, banned builtins and attributes, no private/dunder access.
2. Separate process in isolated mode, empty environment, temporary working directory.
3. Restricted builtins and import hook inside the child, network disabled.
4. CPU and memory limits (POSIX rlimits, or a job object on Windows), a file-size
   limit on POSIX, plus a wall-clock timeout.

For production use, run the executor inside a container or VM as well.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

ALLOWED_IMPORTS = {
    "pandas", "numpy", "matplotlib", "math", "statistics", "datetime", "re",
    "collections", "itertools", "json", "calendar", "functools", "decimal",
    "fractions", "string", "random", "scipy",
}

FORBIDDEN_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "input", "globals", "locals",
    "vars", "getattr", "setattr", "delattr", "breakpoint", "exit", "quit", "help",
    "memoryview", "dir", "os", "sys", "subprocess", "socket", "importlib",
}

FORBIDDEN_ATTRS = {
    # file and network I/O through pandas / matplotlib
    "read_csv", "read_excel", "read_json", "read_pickle", "read_sql", "read_sql_query",
    "read_html", "read_parquet", "read_table", "read_fwf", "read_clipboard", "read_feather",
    "read_hdf", "read_xml", "read_orc", "read_stata", "read_sas", "read_spss",
    "to_csv", "to_excel", "to_json", "to_pickle", "to_sql", "to_parquet", "to_clipboard",
    "to_hdf", "to_feather", "to_stata", "to_xml", "to_orc", "to_latex",
    "savefig", "imsave", "imread", "load", "save", "savez", "savetxt", "loadtxt", "genfromtxt",
    "fromfile", "tofile", "memmap",
    # reaching OS modules through library objects
    "os", "sys", "io", "subprocess", "system", "popen", "spawn", "environ", "builtins",
    "importlib", "pickle", "shutil", "socket", "urllib", "ctypes", "eval",
}

DEFAULT_TIMEOUT = 20
RUNNER = Path(__file__).with_name("_runner.py")


def validate_code(code: str) -> list[str]:
    """Return a list of human-readable violations (empty list means the code is allowed)."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return [f"SyntaxError: {e.msg} (line {e.lineno})"]
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    problems.append(f"Import of '{a.name}' is not allowed")
        elif isinstance(node, ast.ImportFrom):
            if node.level != 0 or (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                problems.append(f"Import from '{node.module}' is not allowed")
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES or node.id.startswith("__"):
                problems.append(f"Use of '{node.id}' is not allowed")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("_"):
                problems.append(f"Access to private attribute '{node.attr}' is not allowed")
            elif node.attr in FORBIDDEN_ATTRS:
                problems.append(f"Use of '.{node.attr}' is not allowed (file/system access)")
    # keep order, drop duplicates
    return list(dict.fromkeys(problems))


@dataclass
class ExecResult:
    ok: bool
    result: object = None
    stdout: str = ""
    error: str | None = None
    figures: list[bytes] = field(default_factory=list)
    duration: float = 0.0
    blocked: bool = False  # True when the static check rejected the code

    def to_dict(self) -> dict:
        return {"ok": self.ok, "result": self.result, "stdout": self.stdout,
                "error": self.error, "n_figures": len(self.figures),
                "duration": round(self.duration, 3), "blocked": self.blocked}


def run_code(code: str, data_path: str | os.PathLike, timeout: int = DEFAULT_TIMEOUT) -> ExecResult:
    """Execute ``code`` with the dataset loaded as ``df``. Never raises."""
    t0 = time.time()
    problems = validate_code(code)
    if problems:
        return ExecResult(False, error="Blocked by sandbox: " + "; ".join(problems),
                          duration=time.time() - t0, blocked=True)
    with tempfile.TemporaryDirectory(prefix="datapilot_") as wd:
        Path(wd, "code.py").write_text(code, encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": wd, "MPLCONFIGDIR": wd,
               "MPLBACKEND": "Agg", "PYTHONHASHSEED": "0"}
        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(RUNNER), wd, str(Path(data_path).resolve()), str(timeout)],
                cwd=wd, env=env, capture_output=True, text=True, timeout=timeout + 5,
            )
        except subprocess.TimeoutExpired:
            return ExecResult(False, error=f"Execution timed out after {timeout} seconds",
                              duration=time.time() - t0)
        out_file = Path(wd, "out.json")
        if not out_file.exists():
            msg = (proc.stderr or "").strip().splitlines()
            tail = msg[-1] if msg else f"process exited with code {proc.returncode}"
            # SIGXCPU on POSIX; on Windows the job object's CPU-time limit ends the
            # process with STATUS_QUOTA_EXCEEDED (0xC0000044) or ERROR_NOT_ENOUGH_QUOTA (1816)
            if proc.returncode in (-24, 1816, 0xC0000044):
                tail = f"CPU time limit exceeded ({timeout} s): the code is too slow or loops forever"
            elif proc.returncode in (-9, -11, 0xC0000017) or "MemoryError" in (proc.stderr or ""):
                tail = f"Killed by resource limits (CPU time over {timeout} s or memory over 3 GB)"
            return ExecResult(False, error=f"Execution failed: {tail}", duration=time.time() - t0)
        data = json.loads(out_file.read_text(encoding="utf-8"))
        figs = [Path(wd, f).read_bytes() for f in data.get("figures", []) if Path(wd, f).exists()]
        return ExecResult(ok=bool(data["ok"]), result=data.get("result"), stdout=data.get("stdout", ""),
                          error=data.get("error"), figures=figs, duration=time.time() - t0)
