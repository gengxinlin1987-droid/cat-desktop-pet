"""逐像素透明的桌面窗口（Win32 分层窗口 + UpdateLayeredWindow）。

为什么不用 tkinter 的 ``-transparentcolor``：那只能整块抠掉一种颜色，边缘会
出现锯齿，也无法做半透明。分层窗口可以每帧把一整张预乘 alpha 的位图交给
GDI，得到真正的柔和边缘，并且**透明像素天然点击穿透**（鼠标点桌面不会被挡）。

本模块只负责"窗口 + 点消息"，不含任何渲染逻辑。
"""
from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

# --------------------------------------------------------------------- 常量
WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
CS_DBLCLKS = 0x0008

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
BI_RGB = 0

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_PAINT = 0x000F
WM_NULL = 0x0000
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016
WM_DISPLAYCHANGE = 0x007E
WM_COMMAND = 0x0111
WM_APP = 0x8000

MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_CHECKED = 0x0008
MF_GRAYED = 0x0001
TPM_RETURNCMD = 0x0100
TPM_RIGHTBUTTON = 0x0002

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT,
                             wintypes.WPARAM, wintypes.LPARAM)


# --------------------------------------------------------------------- 结构体
class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


# --------------------------------------------------------------- 函数原型声明
# 64 位下句柄是 8 字节，不显式声明 argtypes/restype 会被截断成 int32，
# 症状是窗口完全透明或直接崩掉——这是分层窗口最容易踩的坑。
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                  wintypes.WPARAM, wintypes.LPARAM]
user32.RegisterClassExW.restype = wintypes.WORD
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR,
                                   wintypes.LPCWSTR, wintypes.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UpdateLayeredWindow.restype = wintypes.BOOL
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
    ctypes.POINTER(wintypes.SIZE), wintypes.HDC, ctypes.POINTER(wintypes.POINT),
    wintypes.COLORREF, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.SetCapture.argtypes = [wintypes.HWND]
user32.ReleaseCapture.argtypes = []
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                wintypes.WPARAM, wintypes.LPARAM]
user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, wintypes.BOOL]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                wintypes.UINT]
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t,
                               wintypes.LPCWSTR]
user32.TrackPopupMenu.restype = ctypes.c_int
user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                  wintypes.LPVOID]
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.LoadCursorW.restype = wintypes.HANDLE
user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPVOID]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]

gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.POINTER(BITMAPINFOHEADER),
                                   wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                   wintypes.HANDLE, wintypes.DWORD]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]

SM_CXSCREEN, SM_CYSCREEN = 0, 1
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
HWND_TOPMOST, HWND_NOTOPMOST = wintypes.HWND(-1), wintypes.HWND(-2)
SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE = 0x0002, 0x0001, 0x0010


def primary_screen() -> tuple[int, int]:
    return (user32.GetSystemMetrics(SM_CXSCREEN),
            user32.GetSystemMetrics(SM_CYSCREEN))


def work_area() -> tuple[int, int, int, int]:
    """桌面可用区域 (left, top, right, bottom)，已扣除任务栏。"""
    rect = wintypes.RECT()
    SPI_GETWORKAREA = 0x0030
    if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        if rect.right > rect.left and rect.bottom > rect.top:
            return rect.left, rect.top, rect.right, rect.bottom
    w, h = primary_screen()
    return 0, 0, w, h


def cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def enable_dpi_awareness() -> None:
    """让 1 像素就是 1 像素，否则高分屏上整只猫会被系统拉伸模糊。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:                                        # noqa: BLE001
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:                                        # noqa: BLE001
        pass


class LayeredWindow:
    """一块可以随意摆姿势的"透明画布"。

    ``on_*`` 属性是留给上层的回调，签名见各属性注释。
    """

    _class_registered = False

    def __init__(self, width: int, height: int, *, topmost: bool = True,
                 title: str = "CatPet"):
        self.width = int(width)
        self.height = int(height)
        self.topmost = topmost
        self.title = title

        self.hwnd: int | None = None
        self._visible = False
        self._hdc_screen = None
        self._hdc_mem = None
        self._hbmp = None
        self._bits = None
        self._old_obj = None
        self._wndproc_ref = None          # 必须持引用，否则回调被 GC 掉会崩

        # —— 回调（由 app 赋值）——
        self.on_click = None              # (x, y) -> None：左键单击
        self.on_double_click = None       # (x, y) -> None
        self.on_drag_start = None         # () -> None
        self.on_drag_move = None          # (dx, dy) -> None
        self.on_drag_end = None           # () -> None
        self.on_right_click = None        # () -> None：由 app 自己弹菜单
        self.on_query_end_session = None  # () -> bool
        self.on_end_session = None        # () -> None
        self.on_display_change = None     # () -> None

        self._pressed = False
        self._drag_origin = (0, 0)
        self._moved = 0

    # ---------------------------------------------------------------- 生命周期
    def create(self, x: int, y: int) -> None:
        self._register_class()
        ex_style = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        if self.topmost:
            ex_style |= WS_EX_TOPMOST
        hinstance = ctypes.windll.kernel32.GetModuleHandleW(None)
        self.hwnd = user32.CreateWindowExW(
            ex_style, "CatPetLayerWindow", self.title, WS_POPUP,
            int(x), int(y), self.width, self.height,
            None, None, hinstance, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        self._create_surface()

    def destroy(self) -> None:
        self._free_surface()
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None

    def _register_class(self) -> None:
        if LayeredWindow._class_registered:
            return
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = CS_DBLCLKS
        wc.lpfnWndProc = self._make_wndproc()
        wc.hInstance = ctypes.windll.kernel32.GetModuleHandleW(None)
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))  # IDC_ARROW
        wc.lpszClassName = "CatPetLayerWindow"
        if not user32.RegisterClassExW(ctypes.byref(wc)):
            err = ctypes.get_last_error()
            if err not in (0, 1410):        # 1410 = 类已存在
                raise ctypes.WinError(err)
        LayeredWindow._class_registered = True

    def _make_wndproc(self) -> WNDPROC:
        def handler(hwnd, msg, wparam, lparam):
            try:
                result = self._handle(hwnd, msg, wparam, lparam)
            except Exception:                               # noqa: BLE001
                log.exception("窗口消息处理异常 msg=0x%04X", msg)
                result = None
            if result is not None:
                return result
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(handler)
        return self._wndproc_ref

    # ------------------------------------------------------------------ 表面
    def _create_surface(self) -> None:
        self._free_surface()
        self._hdc_screen = user32.GetDC(None)
        self._hdc_mem = gdi32.CreateCompatibleDC(self._hdc_screen)
        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = self.width
        bmi.biHeight = -self.height          # 负数 = 自上而下，和 numpy 一致
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = BI_RGB
        bits = ctypes.c_void_p()
        self._hbmp = gdi32.CreateDIBSection(
            self._hdc_screen, ctypes.byref(bmi), 0, ctypes.byref(bits),
            None, 0)
        if not self._hbmp:
            raise ctypes.WinError(ctypes.get_last_error())
        self._bits = bits
        self._old_obj = gdi32.SelectObject(self._hdc_mem, self._hbmp)

    def _free_surface(self) -> None:
        if self._hdc_mem and self._old_obj:
            gdi32.SelectObject(self._hdc_mem, self._old_obj)
        self._old_obj = None
        if self._hbmp:
            gdi32.DeleteObject(self._hbmp)
        self._hbmp = None
        self._bits = None
        if self._hdc_mem:
            gdi32.DeleteDC(self._hdc_mem)
        self._hdc_mem = None
        if self._hdc_screen:
            user32.ReleaseDC(None, self._hdc_screen)
        self._hdc_screen = None

    def resize(self, width: int, height: int) -> None:
        width, height = int(width), int(height)
        if width == self.width and height == self.height:
            return
        self.width, self.height = width, height
        if self.hwnd:
            user32.SetWindowPos(self.hwnd, None, 0, 0, width, height,
                                SWP_NOMOVE | SWP_NOACTIVATE)
            self._create_surface()

    # ------------------------------------------------------------------ 绘制
    def blit(self, bgra: bytes, x: int | None = None, y: int | None = None) -> None:
        """把预乘 alpha 的 BGRA 数据推到屏幕上（一次系统调用，无中间拷贝）。"""
        if not self.hwnd or not self._bits:
            return
        expected = self.width * self.height * 4
        if len(bgra) != expected:
            raise ValueError(f"位图大小不符: {len(bgra)} != {expected}")
        ctypes.memmove(self._bits, bgra, expected)
        pos = self.position()
        dst = wintypes.POINT(int(x if x is not None else pos[0]),
                             int(y if y is not None else pos[1]))
        size = wintypes.SIZE(self.width, self.height)
        src = wintypes.POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(self.hwnd, self._hdc_screen,
                                   ctypes.byref(dst), ctypes.byref(size),
                                   self._hdc_mem, ctypes.byref(src), 0,
                                   ctypes.byref(blend), ULW_ALPHA)

    def move(self, x: int, y: int) -> None:
        if self.hwnd:
            user32.SetWindowPos(self.hwnd, None, int(x), int(y), 0, 0,
                                SWP_NOSIZE | SWP_NOACTIVATE)

    def position(self) -> tuple[int, int]:
        rect = wintypes.RECT()
        if self.hwnd:
            user32.GetWindowRect(self.hwnd, ctypes.byref(rect))
            return rect.left, rect.top
        return 0, 0

    def show(self, visible: bool = True) -> None:
        if not self.hwnd:
            return
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE if visible else SW_HIDE)
        self._visible = visible

    def set_topmost(self, on: bool) -> None:
        self.topmost = on
        if self.hwnd:
            user32.SetWindowPos(self.hwnd, HWND_TOPMOST if on else HWND_NOTOPMOST,
                                0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    # ------------------------------------------------------------------ 菜单
    def show_menu(self, items: list[tuple[int, str, bool]]) -> int:
        """弹出右键菜单并返回被点中的命令 ID（0 表示没选）。"""
        hmenu = user32.CreatePopupMenu()
        try:
            for cmd, label, checked in items:
                if label == "-":
                    user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                else:
                    flags = MF_STRING | (MF_CHECKED if checked else 0)
                    user32.AppendMenuW(hmenu, flags, cmd, label)
            x, y = cursor_pos()
            user32.SetForegroundWindow(self.hwnd)
            cmd = user32.TrackPopupMenu(
                hmenu, TPM_RETURNCMD | TPM_RIGHTBUTTON, x, y, 0, self.hwnd, None)
            user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
            return int(cmd)
        finally:
            user32.DestroyMenu(hmenu)

    # ------------------------------------------------------------------ 消息
    def pump(self) -> int:
        """处理当前所有待处理消息，返回处理条数（不阻塞）。"""
        msg = wintypes.MSG()
        count = 0
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
            count += 1
            if count > 200:
                break
        return count

    def _handle(self, hwnd, msg, wparam, lparam):
        if msg == WM_PAINT:
            # 分层窗口内容由 ULW 提供，这里只需要把无效区标记为已处理
            ps = wintypes.PAINTSTRUCT()
            user32.BeginPaint(hwnd, ctypes.byref(ps))
            user32.EndPaint(hwnd, ctypes.byref(ps))
            return 0
        if msg == WM_MOUSEMOVE:
            if self._pressed:
                x, y = _lo_word(lparam), _hi_word(lparam)
                dx = x - self._drag_origin[0]
                dy = y - self._drag_origin[1]
                self._moved = max(self._moved, abs(dx) + abs(dy))
                if self.on_drag_move and self._moved > 2:
                    self.on_drag_move(dx, dy)
            return 0
        if msg == WM_LBUTTONDOWN:
            self._pressed = True
            self._moved = 0
            self._drag_origin = (_lo_word(lparam), _hi_word(lparam))
            user32.SetCapture(hwnd)
            return 0
        if msg == WM_LBUTTONUP:
            user32.ReleaseCapture()
            was_pressed, moved = self._pressed, self._moved
            self._pressed = False
            if was_pressed and moved > 2:
                if self.on_drag_end:
                    self.on_drag_end()
            elif was_pressed and self.on_click:
                self.on_click(_lo_word(lparam), _hi_word(lparam))
            return 0
        if msg == WM_LBUTTONDBLCLK:
            if self.on_double_click:
                self.on_double_click(_lo_word(lparam), _hi_word(lparam))
            return 0
        if msg == WM_RBUTTONUP:
            if self.on_right_click:
                self.on_right_click()
            return 0
        if msg == WM_QUERYENDSESSION:
            if self.on_query_end_session:
                return 1 if self.on_query_end_session() else 0
            return 1
        if msg == WM_ENDSESSION:
            if self.on_end_session:
                self.on_end_session()
            return 0
        if msg == WM_DISPLAYCHANGE:
            if self.on_display_change:
                self.on_display_change()
            return 0
        if msg == WM_CLOSE:
            if self.on_end_session:
                self.on_end_session()
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return None


def _lo_word(value: int) -> int:
    """鼠标消息里坐标是 16 位有符号数，直接取低位并做符号扩展。"""
    raw = value & 0xFFFF
    return raw - 0x10000 if raw >= 0x8000 else raw


def _hi_word(value: int) -> int:
    raw = (value >> 16) & 0xFFFF
    return raw - 0x10000 if raw >= 0x8000 else raw
