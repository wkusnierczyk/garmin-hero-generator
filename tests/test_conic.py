import numpy as np

from garmin_hero_generator.conic import ellipse, fit_conic, from_ellipse, residuals, robust_fit


def ellipse_points(centre, a, b, theta_deg, n=360):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    th = np.radians(theta_deg)
    x, y = a * np.cos(t), b * np.sin(t)
    return np.c_[
        centre[0] + x * np.cos(th) - y * np.sin(th), centre[1] + x * np.sin(th) + y * np.cos(th)
    ]


def test_fit_recovers_ellipse():
    pts = ellipse_points((400, 300), 120, 80, 25)
    centre, a, b, theta = ellipse(fit_conic(pts))
    assert np.allclose(centre, (400, 300), atol=1e-6)
    assert abs(a - 120) < 1e-6 and abs(b - 80) < 1e-6
    assert abs((np.degrees(theta) - 25 + 90) % 180 - 90) < 1e-6
    assert np.all(residuals(fit_conic(pts), pts) < 1e-6)


def test_robust_drops_outliers():
    pts = ellipse_points((400, 300), 120, 80, 25)
    bad = np.arange(0, 360, 10)
    out = pts.copy()
    out[bad] += (
        20 * (pts[bad] - (400, 300)) / np.linalg.norm(pts[bad] - (400, 300), axis=1)[:, None]
    )
    C, keep = robust_fit(out)
    centre = ellipse(C)[0]
    assert np.linalg.norm(centre - (400, 300)) < 0.05
    assert not keep[bad].any()
    assert keep.sum() == 360 - len(bad)


def test_dropped_point_can_return():
    pts = ellipse_points((400, 300), 120, 80, 25, n=60)
    out = np.r_[pts, pts[:3] + (0, 20.0)]  # three outliers spoil the first fit
    first = residuals(fit_conic(out), out)
    assert (first[:60] >= max(1.5, 2 * np.percentile(first, 70))).any()  # good points dropped
    keep = robust_fit(out)[1]
    assert keep[:60].all() and not keep[60:].any()


def test_not_an_ellipse():
    t = np.linspace(-2, 2, 50)
    hyperbola = np.r_[np.c_[np.cosh(t), np.sinh(t)], np.c_[-np.cosh(t), np.sinh(t)]] * 50 + 300
    assert ellipse(fit_conic(hyperbola)) is None


def test_from_ellipse_roundtrip():
    C = from_ellipse(np.array([400.0, 300.0]), 120, 80, np.radians(25))
    pts = ellipse_points((400, 300), 120, 80, 25)
    assert np.all(residuals(C, pts) < 1e-9)
    centre, a, b, _ = ellipse(C)
    assert np.allclose(centre, (400, 300)) and abs(a - 120) < 1e-9 and abs(b - 80) < 1e-9
