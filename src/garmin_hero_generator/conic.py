"""Conics fitted to points, for ``register``'s ellipses. numpy only.

A conic is a symmetric 3x3 matrix C: the points p = (x, y, 1) with pᵀCp = 0.
"""

from __future__ import annotations

import numpy as np


def fit_conic(points: np.ndarray) -> np.ndarray:
    """The least-squares conic through ``points``, Hartley-normalised: centred and scaled to unit
    RMS distance before the fit, so that the result does not depend on where the points are."""
    pts = np.asarray(points, float)
    mean = pts.mean(axis=0)
    scale = np.sqrt(((pts - mean) ** 2).sum(axis=1).mean())
    x, y = ((pts - mean) / scale).T
    design = np.c_[x * x, x * y, y * y, x, y, np.ones_like(x)]
    a, b, c, d, e, f = np.linalg.svd(design)[2][-1]
    normalised = np.array([[a, b / 2, d / 2], [b / 2, c, e / 2], [d / 2, e / 2, f]])
    t = np.array([[1 / scale, 0, -mean[0] / scale], [0, 1 / scale, -mean[1] / scale], [0, 0, 1]])
    return t.T @ normalised @ t


def residuals(conic: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Each point's first-order distance to the conic, |pᵀCp| / ‖∇(pᵀCp)‖, in the points' units."""
    p = np.c_[np.asarray(points, float), np.ones(len(points))]
    value = np.einsum("ij,jk,ik->i", p, conic, p)
    gradient = 2 * (p @ conic)[:, :2]
    return np.abs(value) / np.maximum(np.linalg.norm(gradient, axis=1), 1e-12)


def robust_fit(points: np.ndarray, tol: float = 1.5, rounds: int = 4):
    """A conic refitted ``rounds`` times, each time without the points whose residual is at least
    max(tol, twice the 70th percentile of the kept points' residuals). Every point is tested again
    each round, so a dropped point can come back. Returns the conic and the kept points' mask."""
    pts = np.asarray(points, float)
    keep = np.ones(len(pts), bool)
    conic = fit_conic(pts)
    for _ in range(rounds):
        res = residuals(conic, pts)
        keep = res < max(tol, 2 * np.percentile(res[keep], 70))
        if keep.sum() < 5:
            break
        conic = fit_conic(pts[keep])
    return conic, keep


def from_ellipse(centre, a: float, b: float, theta: float) -> np.ndarray:
    """The conic of the ellipse with this centre, semi-axes a and b, and axis a at theta radians."""
    rotation = np.array([[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]])
    m = rotation @ np.diag([1 / a**2, 1 / b**2]) @ rotation.T
    c = np.asarray(centre, float)
    conic = np.zeros((3, 3))
    conic[:2, :2] = m
    conic[:2, 2] = conic[2, :2] = -m @ c
    conic[2, 2] = c @ m @ c - 1
    return conic


def ellipse(conic: np.ndarray):
    """The conic as an ellipse: (centre, a, b, theta), a ≥ b the semi-axes and theta the angle of
    axis a in radians (y down, clockwise on screen). None when the conic is not a real ellipse."""
    m = conic[:2, :2]
    try:
        centre = np.linalg.solve(m, -conic[:2, 2])
    except np.linalg.LinAlgError:
        return None
    k = float(np.r_[centre, 1] @ conic @ np.r_[centre, 1])
    values, vectors = np.linalg.eigh(m)
    if k == 0 or not np.all(values * -k > 0):
        return None
    axes = np.sqrt(-k / values)
    i = int(np.argmax(axes))
    theta = float(np.arctan2(vectors[1, i], vectors[0, i]))
    return centre, float(axes[i]), float(axes[1 - i]), theta
