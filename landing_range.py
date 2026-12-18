"""Net end-of-season landing range for team pages.

Dec 17, 2026, Ron approved displaying this on team pages.
Source: comparisons/uncertainty_probabilities_2026-12-17.md.

The landing SD is the empirical standard deviation of
(snapshot Net minus end-of-season Net) by games-played bucket,
pooled as the mean of the two cross-season directions
(fit 2024-25 test 2025-26, and fit 2025-26 test 2024-25).
Pooled 80% coverage was about 81% in both directions
(80.8% and 80.9%), so the label is honest.

This is the flat GP-bucket version. The research also tested
scaling each team by its ridge standard error inside the
bucket; that was only slightly sharper (held-out Gaussian
NLL 2.3428 vs 2.3449 one direction, 2.3593 vs 2.3599 the
other), so the display uses games played alone and needs no
covariance computation in the site build.

The range answers where the published Net is expected to
land by season end. It is not a confidence interval for
true strength; that scale is wider.
"""

import math

# (max games played in bucket, landing SD in Net points)
LANDING_SD_BY_GP = (
    (6, 4.08),
    (9, 3.87),
    (12, 3.21),
    (16, 2.77),
    (21, 1.98),
    (None, 1.28),  # 22+ games
)

Z_80 = 1.2815515655


def _valid_gp(gp):
    """Games played as a non-negative int, or None."""
    try:
        value = float(gp)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return int(value)


def _valid_net(net):
    try:
        value = float(net)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def landing_sd(gp):
    """Empirical landing SD for a games-played count, or None."""
    games = _valid_gp(gp)
    if games is None:
        return None
    for max_gp, sd in LANDING_SD_BY_GP:
        if max_gp is None or games <= max_gp:
            return sd
    return None


def landing_half_width(gp):
    """80% landing half-width in Net points, or None."""
    sd = landing_sd(gp)
    return None if sd is None else Z_80 * sd


def landing_range(net, gp):
    """(low, high, half_width) for Net at gp games, or None."""
    value = _valid_net(net)
    half = landing_half_width(gp)
    if value is None or half is None:
        return None
    return value - half, value + half, half


def _signed1(value):
    rounded = round(float(value), 1)
    if rounded == 0:
        rounded = 0.0
    return f"{rounded:+.1f}"


def format_landing_range(net, gp):
    """Display text, or '' when net/gp are missing or invalid.

    Example: Net 45.7 at 11 games gives
    'Net +45.7 ±4.1 · 80% end-of-season landing range
    +41.6 to +49.8'.
    """
    result = landing_range(net, gp)
    if result is None:
        return ""
    low, high, half = result
    return (f"Net {_signed1(net)} ±{half:.1f} · "
            f"80% end-of-season landing range "
            f"{_signed1(low)} to {_signed1(high)}")
