"""渲染图元：椭球（sphere / ellipsoid）。

整只猫由几十个带朝向的椭球拼成——这和"层叠纸片"的二维贴图完全不同：
每个椭球在三维空间中有体积、有法线、有前后遮挡，因此旋转、俯仰、
侧身时轮廓与明暗都会跟着真实变化。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence

import numpy as np

Color = Sequence[float]
Pattern = Callable[[np.ndarray, np.ndarray], np.ndarray]


@dataclass
class Ellipsoid:
    """三维椭球。

    center   世界坐标中心
    radii    三个半轴长度（局部 X/Y/Z）
    rotation 3x3 旋转矩阵（局部轴 -> 世界轴）
    color    RGB，0~255
    gloss    高光强度 0~1
    ao       额外环境遮蔽系数（越小越暗）
    pattern  可选函数 (world_points, normals) -> RGB(N,3)，
             用于条纹、毛色过渡等程序化花纹
    """

    center: np.ndarray
    radii: np.ndarray
    rotation: np.ndarray = field(default_factory=lambda: np.eye(3))
    color: Color = (235, 235, 235)
    gloss: float = 0.06
    ao: float = 1.0
    pattern: Optional[Pattern] = None

    def scaled(self, factor: float) -> "Ellipsoid":
        return Ellipsoid(
            center=self.center * factor,
            radii=self.radii * factor,
            rotation=self.rotation,
            color=self.color,
            gloss=self.gloss,
            ao=self.ao,
            pattern=self.pattern,
        )

    def moved(self, offset: np.ndarray) -> "Ellipsoid":
        return Ellipsoid(
            center=self.center + offset,
            radii=self.radii,
            rotation=self.rotation,
            color=self.color,
            gloss=self.gloss,
            ao=self.ao,
            pattern=self.pattern,
        )


def sphere_chain(
    points: Sequence[np.ndarray],
    radii: Sequence[float],
    color: Color,
    gloss: float = 0.06,
    pattern: Optional[Pattern] = None,
) -> list[Ellipsoid]:
    """沿一条折线铺一串球，用于尾巴、躯干这类柔软体积。"""
    return [
        Ellipsoid(np.asarray(p, dtype=np.float64), np.array([r, r, r]),
                  np.eye(3), color, gloss, 1.0, pattern)
        for p, r in zip(points, radii)
    ]


def capsule(
    start: np.ndarray,
    end: np.ndarray,
    radius_start: float,
    radius_end: float,
    color: Color,
    gloss: float = 0.06,
    pattern: Optional[Pattern] = None,
    rotation: Optional[np.ndarray] = None,
) -> Ellipsoid:
    """一段可看成椭球的肢体（两端半径不同时取平均，靠两端的球补形）。"""
    start = np.asarray(start, dtype=np.float64)
    end = np.asarray(end, dtype=np.float64)
    axis = end - start
    length = float(np.linalg.norm(axis))
    mid = (start + end) * 0.5
    rot = rotation if rotation is not None else _align_matrix(axis)
    radius = (radius_start + radius_end) * 0.5
    return Ellipsoid(mid, np.array([radius, max(length * 0.5, 1e-3), radius]),
                     rot, color, gloss, 1.0, pattern)


def _align_matrix(direction: np.ndarray) -> np.ndarray:
    from .math3d import align_y

    return align_y(direction)
