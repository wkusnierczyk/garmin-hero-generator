"""Perspective maps between four point pairs, in continuous coordinates."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

Point = tuple[float, float]


def homography(src: Sequence[Point], dst: Sequence[Point]) -> np.ndarray:
    """The 3x3 map taking each of the four ``src`` points to its ``dst`` point."""
    rows, rhs = [], []
    for (x, y), (u, v) in zip(src, dst):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        rhs += [u, v]
    h = np.linalg.solve(np.array(rows, float), np.array(rhs, float))
    return np.append(h, 1.0).reshape(3, 3)


def apply(h: np.ndarray, points) -> np.ndarray:
    p = np.c_[np.asarray(points, float), np.ones(len(points))] @ h.T
    return p[:, :2] / p[:, 2:]


def pillow_coeffs(h: np.ndarray) -> tuple[float, ...]:
    """Pillow's PERSPECTIVE data for ``h``: it maps output to input, so it is built from h⁻¹."""
    inverse = np.linalg.inv(h)
    inverse = inverse / inverse[2, 2]
    return tuple(inverse.flatten()[:8])
