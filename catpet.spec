# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：把桌面猫咪做成一个可以直接发给别人双击的 exe。

    python -m PyInstaller catpet.spec --noconfirm --clean

产物：dist/CatPet.exe（单文件，双击即跑；素材和依赖都在里面）
"""
from PyInstaller.utils.hooks import collect_all

# 素材：猫的序列帧 + 程序图标。assets/sprites 里的 meta.json / frames.npy 都要带上。
datas = [
    ("assets/sprites", "assets/sprites"),
    ("assets/app.ico", "assets"),
]

binaries = []
hiddenimports = []

# winsdk 是 Windows OCR（微信提醒认字用），pywinrt 生成的一堆 .pyd 靠动态加载，
# 只写模块名猜不全，整包收进来最稳；拿不到也只是"微信提醒不可用"，不会崩。
for pkg in ("winsdk",):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# edge-tts 是异步的，内部按名字导入各家模块，显式列一遍。
hiddenimports += [
    "edge_tts",
    "edge_tts.communicate",
    "edge_tts.exceptions",
    "aiohttp",
    "win32com",
    "win32com.client",
    "pythoncom",
    "pywintypes",
    "win32api",
    "win32con",
    "win32gui",
    "tkinter",
    "tkinter.filedialog",
    "tkinter.messagebox",
    "sqlite3",
]

# 只在做素材的工具里用得到，别打进 exe。
excludes = [
    "cv2", "opencv-python",
    "matplotlib", "pandas", "scipy", "sympy",
    "IPython", "notebook", "jupyter",
    "pytest", "sphinx",
    "PyQt5", "PySide2", "PySide6", "wx",
]

a = Analysis(
    ["main.pyw"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="CatPet",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                      # 压缩壳容易被杀软误报，宁可不压
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/app.ico",
    version="pack/version_info.txt",
)
