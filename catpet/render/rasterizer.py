"""基于椭球 impostor 的软件三维渲染器（numpy 实现）。

思路：每个椭球都能在屏幕空间解析地求出可见表面——对每个像素沿视线解
一次二次方程，就能拿到最近交点与曲面法线，再用 z-buffer 做遮挡。于是：

* 有真实的前后遮挡（转头、侧身时各部件会互相遮挡）
* 有随姿态变化的明暗（法线连续，不是贴图分层）
* 有体积感的边缘光与接地暗部

输出是**预乘 alpha** 的位图：Windows 的 UpdateLayeredWindow 正好需要这种
格式，同时也避免了缩放时边缘泛黑。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .primitives import Ellipsoid

# 光源方向（相机空间），来自左上前方
_LIGHT = np.array([-0.42, 0.62, 0.66], dtype=np.float32)
_LIGHT /= np.linalg.norm(_LIGHT)
_HALF = _LIGHT + np.array([0.0, 0.0, 1.0], dtype=np.float32)
_HALF /= np.linalg.norm(_HALF)


@dataclass
class Camera:
    """正交相机 + 轻微俯视。scale 是像素/单位，ox、oy 是模型原点的像素位置。"""

    scale: float
    ox: float
    oy: float
    pitch_deg: float = 13.0

    def view_matrix(self) -> np.ndarray:
        p = math.radians(self.pitch_deg)
        c, s = math.cos(p), math.sin(p)
        return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])

    def project(self, point: np.ndarray) -> tuple[float, float, float]:
        """世界坐标 -> (屏幕 x, 屏幕 y, 深度)。"""
        v = self.view_matrix() @ np.asarray(point, dtype=np.float64)
        return (self.ox + self.scale * v[0], self.oy - self.scale * v[1], float(v[2]))


class SceneRenderer:
    """把一组椭球渲染成带 alpha 的位图。"""

    def __init__(self, width: int, height: int, supersample: int = 2,
                 ambient: float = 0.40, diffuse: float = 0.78,
                 rim: float = 0.32, specular: float = 1.0) -> None:
        self.width = int(width)
        self.height = int(height)
        self.ss = max(1, int(supersample))
        self.bw = self.width * self.ss
        self.bh = self.height * self.ss
        self.ambient = ambient
        self.diffuse = diffuse
        self.rim = rim
        self.specular = specular
        # 复用缓冲，避免每帧重新分配几 MB 内存
        self._rgb = np.zeros((self.bh, self.bw, 3), dtype=np.float32)
        self._zbuf = np.empty((self.bh, self.bw), dtype=np.float32)
        self._cover = np.empty((self.bh, self.bw), dtype=bool)
        self._out = np.empty((self.bh, self.bw, 4), dtype=np.float32)

    # ------------------------------------------------------------------ 主流程
    def render(self, parts: Sequence[Ellipsoid], camera: Camera) -> np.ndarray:
        """返回 float32 的 (bh, bw, 4) 预乘 alpha 缓冲区，数值 0~255。

        注意：返回的是内部复用的缓冲区，下次 render 会覆盖它。
        """
        rgb, zbuf, cover = self._rgb, self._zbuf, self._cover
        rgb.fill(0.0)
        zbuf.fill(-1e9)
        cover.fill(False)
        view = camera.view_matrix().astype(np.float32)
        for part in parts:
            self._draw_part(part, camera, view, rgb, zbuf, cover)

        out = self._out
        out[..., :3] = rgb
        np.copyto(out[..., 3], cover)
        out[..., 3] *= 255.0
        return out

    # ------------------------------------------------------------------ 单个椭球
    def _draw_part(self, part: Ellipsoid, camera: Camera, view: np.ndarray,
                   rgb: np.ndarray, zbuf: np.ndarray, cover: np.ndarray) -> None:
        radii = np.maximum(np.asarray(part.radii, dtype=np.float64), 1e-4)
        rot = np.asarray(part.rotation, dtype=np.float64)
        base_m = rot @ np.diag(1.0 / (radii ** 2)) @ rot.T
        m = view @ base_m @ view.T
        centre = view @ np.asarray(part.center, dtype=np.float64)

        # 缓冲区是超采样尺寸：原点与单调都用"缓冲像素"，换算回单位时再除以 s
        s = camera.scale * self.ss
        ox = camera.ox * self.ss
        oy = camera.oy * self.ss
        half_x = 1.0 / math.sqrt(max(m[0, 0], 1e-12))
        half_y = 1.0 / math.sqrt(max(m[1, 1], 1e-12))
        x0 = max(int(math.floor(ox + s * (centre[0] - half_x))) - 1, 0)
        x1 = min(int(math.ceil(ox + s * (centre[0] + half_x))) + 1, self.bw)
        y0 = max(int(math.floor(oy - s * (centre[1] + half_y))) - 1, 0)
        y1 = min(int(math.ceil(oy - s * (centre[1] - half_y))) + 1, self.bh)
        if x1 <= x0 or y1 <= y0:
            return

        mf = m.astype(np.float32)
        c2 = np.float32(centre[2])
        a = mf[2, 2]

        xs = ((np.arange(x0, x1, dtype=np.float32) + 0.5) - ox) / s
        ys = (oy - (np.arange(y0, y1, dtype=np.float32) + 0.5)) / s
        d0 = (xs - centre[0]).astype(np.float32)[None, :]
        d1 = (ys - centre[1]).astype(np.float32)[:, None]

        b = 2.0 * (mf[0, 2] * d0 + mf[1, 2] * d1 - a * c2)
        c = (mf[0, 0] * d0 * d0 + mf[1, 1] * d1 * d1
             + 2.0 * mf[0, 1] * (d1 * d0)
             - 2.0 * (mf[0, 2] * d0 + mf[1, 2] * d1) * c2
             + a * c2 * c2 - 1.0)
        disc = b * b - 4.0 * a * c
        inside = disc >= 0.0
        if not inside.any():
            return
        depth = (-b + np.sqrt(np.maximum(disc, 0.0))) / (2.0 * a)
        mask = inside & (depth > zbuf[y0:y1, x0:x1])
        if not mask.any():
            return

        sub_rgb = rgb[y0:y1, x0:x1]
        sub_z = zbuf[y0:y1, x0:x1]
        sub_cover = cover[y0:y1, x0:x1]
        area = (y1 - y0) * (x1 - x0)

        if area <= 6000:
            # 小部件：整块算着色再按遮罩写入，比抽取像素更省（numpy 调用开销占主导）
            ones = np.ones((y1 - y0, x1 - x0), dtype=np.float32)
            colour = self._shade(part, view, d0 * ones, d1 * ones, depth, mf, c2)
            np.copyto(sub_rgb, colour, where=mask[..., None])
            np.copyto(sub_z, depth, where=mask)
        else:
            rows, cols = np.nonzero(mask)
            d0m = d0[0, cols]
            d1m = d1[rows, 0]
            dm = depth[rows, cols]
            colour = self._shade(part, view, d0m, d1m, dm, mf, c2)
            sub_rgb[mask] = colour
            sub_z[mask] = dm
        sub_cover |= mask

    # ------------------------------------------------------------------ 着色
    def _shade(self, part: Ellipsoid, view: np.ndarray, d0: np.ndarray,
               d1: np.ndarray, depth: np.ndarray, mf: np.ndarray,
               c2: np.float32) -> np.ndarray:
        """按相机空间射线求法线并算出颜色。输入可以是任意形状的数组。"""
        d2 = depth - c2

        gx = mf[0, 0] * d0 + mf[0, 1] * d1 + mf[0, 2] * d2
        gy = mf[1, 0] * d0 + mf[1, 1] * d1 + mf[1, 2] * d2
        gz = mf[2, 0] * d0 + mf[2, 1] * d1 + mf[2, 2] * d2
        inv = 1.0 / (np.sqrt(gx * gx + gy * gy + gz * gz) + 1e-9)
        nx = gx * inv
        ny = gy * inv
        nz = gz * inv

        # 漫反射 + 环绕光
        lam = nx * _LIGHT[0] + ny * _LIGHT[1] + nz * _LIGHT[2]
        wrap = np.minimum(np.maximum((lam + 0.32) * 0.7576, 0.0), 1.0)
        shade = wrap * self.diffuse + self.ambient

        # 边缘光（立方代替 pow）
        fr = 1.0 - np.abs(nz)
        shade += (fr * fr * fr) * self.rim

        # 高光（反复平方代替 pow）
        sh = np.maximum(nx * _HALF[0] + ny * _HALF[1] + nz * _HALF[2], 0.0)
        s2 = sh * sh
        s4 = s2 * s2
        s8 = s4 * s4
        shade += (s8 * (s8 * s8)) * (self.specular * part.gloss)

        # 朝下的面更暗
        down = np.minimum(np.maximum(ny, -1.0), 1.0) * 0.5 + 0.5
        shade *= (down * 0.20 + 0.80)

        # 世界坐标（花纹 + 接地衰减）
        v = view
        cx = d0 * v[0, 0] + d1 * v[1, 0] + depth * v[2, 0]
        cy = d0 * v[0, 1] + d1 * v[1, 1] + depth * v[2, 1]
        cz = d0 * v[0, 2] + d1 * v[1, 2] + depth * v[2, 2]
        gnd = np.minimum(np.maximum(cy * 5.0, 0.0), 1.0)
        shade *= (gnd * gnd * (3.0 - 2.0 * gnd)) * 0.28 + 0.72

        # 廉价绒毛明暗
        hsh = cx * 37.0 + cy * 53.0 + cz * 29.0
        hsh -= np.floor(hsh)
        shade *= (hsh * 0.040 + 0.972) * part.ao

        if part.pattern is not None:
            shape = shade.shape
            wp = np.stack([cx.ravel(), cy.ravel(), cz.ravel()], axis=-1)
            nw = np.stack([
                (nx * v[0, 0] + ny * v[1, 0] + nz * v[2, 0]).ravel(),
                (nx * v[0, 1] + ny * v[1, 1] + nz * v[2, 1]).ravel(),
                (nx * v[0, 2] + ny * v[1, 2] + nz * v[2, 2]).ravel(),
            ], axis=-1)
            base = part.pattern(wp, nw).astype(np.float32).reshape(shape + (3,))
        else:
            base = np.asarray(part.color, dtype=np.float32)
        return base * shade[..., None]

    # ------------------------------------------------------------------ 收尾
    def downsample(self, buffer: np.ndarray) -> np.ndarray:
        """超采样缓冲 -> 目标尺寸的预乘 RGBA（2x2 盒式平均）。"""
        if self.ss == 1:
            return np.clip(buffer, 0, 255).astype(np.uint8)
        h, w = self.bh // self.ss, self.bw // self.ss
        blocks = buffer.reshape(h, self.ss, w, self.ss, 4)
        acc = blocks[:, 0, :, 0, :].astype(np.float32)
        for sy in range(self.ss):
            for sx in range(self.ss):
                if sy == 0 and sx == 0:
                    continue
                acc += blocks[:, sy, :, sx, :]
        acc *= 1.0 / (self.ss * self.ss)
        return np.clip(acc, 0, 255).astype(np.uint8)
