"""挑一个“能跑起来”的 Python。

Windows 上常常同时存在好几个解释器：微软商店的占位 python、某些工具自带的
精简 python（没有 tcl/tk，``import tkinter`` 直接报错）、以及装好的官方版。
本模块负责找到带 tkinter 的那个，并优先用 ``pythonw.exe``（无控制台）。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_CACHE: dict[str, bool] = {}
_PROBE = "import tkinter,sys;sys.exit(0)"


def supports_tkinter(exe: str | Path) -> bool:
    exe = str(exe)
    if exe in _CACHE:
        return _CACHE[exe]
    ok = False
    try:
        result = subprocess.run([exe, "-c", _PROBE], timeout=15,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        ok = result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    _CACHE[exe] = ok
    return ok


def candidate_pythons() -> list[Path]:
    """按“越可能可用越靠前”的顺序列出候选解释器。"""
    out: list[Path] = []

    def add(path: Path | str | None) -> None:
        if not path:
            return
        p = Path(path)
        if p.exists() and p not in out:
            out.append(p)

    add(os.environ.get("CATPET_PYTHON"))
    if sys.executable:
        add(sys.executable)
        add(Path(sys.executable).with_name("pythonw.exe"))
    roots = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python",
        Path("C:/"),
        Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Python",
    ]
    for root in roots:
        if not root or not root.exists():
            continue
        try:
            for child in sorted(root.glob("Python3*"), reverse=True):
                add(child / "python.exe")
                add(child / "pythonw.exe")
        except OSError:
            continue
    return out


def best_python(windowed: bool = True) -> Path | None:
    """返回第一个能 import tkinter 的解释器。"""
    for exe in candidate_pythons():
        if not supports_tkinter(exe):
            continue
        if windowed:
            pw = exe.with_name("pythonw.exe")
            if pw.exists():
                return pw
        return exe
    return None
