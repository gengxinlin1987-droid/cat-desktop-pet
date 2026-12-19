"""桌面猫咪 · 启动入口（双击运行，无控制台窗口）。

    pythonw main.pyw
    python -m catpet

如果当前解释器缺少 tcl/tk（某些精简版 Python 会这样），会自动
换一个装得完整的 Python 重新启动自己。
"""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _tk_available() -> bool:
    try:
        import tkinter  # noqa: F401
        return True
    except Exception:                                       # noqa: BLE001
        return False


def _relaunch() -> bool:
    """找一个带 tkinter 的 Python 重启自己。"""
    try:
        from catpet.runtime import best_python
    except Exception:                                       # noqa: BLE001
        return False
    exe = best_python(windowed=False)
    if not exe or os.path.normcase(str(exe)) == os.path.normcase(sys.executable):
        return False
    entry = os.path.join(HERE, "main.pyw")
    if os.path.normcase(os.path.abspath(sys.argv[0])) == os.path.normcase(entry):
        try:
            subprocess.Popen([str(exe), entry], cwd=HERE, close_fds=True)
            return True
        except OSError:
            return False
    return False


def _fatal(message: str) -> None:
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "桌面猫咪", 0x10)
    except Exception:                                       # noqa: BLE001
        print(message)


def main() -> int:
    if not _tk_available():
        if _relaunch():
            return 0
        _fatal("没有找到带 tkinter 的 Python 解释器。\n\n"
               "请安装官方 Python（python.org）后重试，\n"
               "或先执行：pip install pillow numpy pywin32")
        return 1
    from catpet.app import main as run
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
