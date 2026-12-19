"""预乘 alpha 的合成工具。

Windows 分层窗口按预乘 alpha 合成，所以整条管线统一用预乘格式：
"src over dst" 在预乘下就是 ``out = src + dst * (1 - src.a)``，不需要除法。
"""
from __future__ import annotations

import numpy as np
from PIL import Image


def from_pil(img: Image.Image) -> np.ndarray:
    """PIL 直通 alpha 图 -> 预乘 float32 (H, W, 4)，取值 0~255。"""
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    a = arr[..., 3:4] / 255.0
    arr[..., :3] *= a
    return arr


def to_pil(premultiplied: np.ndarray) -> Image.Image:
    """预乘 -> PIL 直通 alpha（仅用于预览或保存）。"""
    arr = np.asarray(premultiplied, dtype=np.float32).copy()
    a = arr[..., 3:4] / 255.0
    safe = np.maximum(a, 1e-4)
    arr[..., :3] = np.where(a > 1e-4, arr[..., :3] / safe, 0.0)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def over(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    """src over dst（两者都是预乘 float32，返回新数组）。"""
    inv = 1.0 - src[..., 3:4] / 255.0
    return src + dst * inv


def over_inplace(dst: np.ndarray, src: np.ndarray) -> None:
    inv = 1.0 - src[..., 3:4] / 255.0
    dst *= inv
    dst += src


def over_image(premultiplied: np.ndarray, img: Image.Image) -> np.ndarray:
    return over(premultiplied, from_pil(img))


def flatten(premultiplied: np.ndarray, background=(255, 255, 255)) -> Image.Image:
    """把预乘图叠到纯色背景上，方便预览。"""
    arr = np.asarray(premultiplied, dtype=np.float32)
    bg = np.array(background, dtype=np.float32)
    inv = 1.0 - arr[..., 3:4] / 255.0
    rgb = arr[..., :3] + bg[None, None, :] * inv
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
