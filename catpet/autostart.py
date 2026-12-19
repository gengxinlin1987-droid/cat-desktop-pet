"""开机自启动：写 HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run。

不需要管理员权限，也不改动系统目录，随时可以关掉。
"""
from __future__ import annotations

import logging
import sys
import winreg
from pathlib import Path

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "CatPet"


def launch_command() -> str:
    """返回一个能被资源管理器执行的启动命令。"""
    if getattr(sys, "frozen", False):            # PyInstaller 打包后的 exe
        return f'"{sys.executable}"'
    from .runtime import best_python

    exe = best_python(windowed=True) or Path(sys.executable).with_name("pythonw.exe")
    entry = Path(__file__).resolve().parents[1] / "main.pyw"
    return f'"{exe}" "{entry}"'


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return bool(value)
    except OSError:
        return False


def enable() -> bool:
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, launch_command())
        log.info("已开启开机自启: %s", launch_command())
        return True
    except OSError as exc:
        log.warning("写入自启注册表失败: %s", exc)
        return False


def disable() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
        log.info("已关闭开机自启")
        return True
    except FileNotFoundError:
        return True
    except OSError as exc:
        log.warning("删除自启注册表失败: %s", exc)
        return False


def apply(enabled: bool) -> bool:
    return enable() if enabled else disable()
