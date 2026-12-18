"""Tests for the Net end-of-season landing range.

Run: python3 test_landing_range.py
"""

import math
from pathlib import Path

from landing_range import (
    Z_80, format_landing_range, landing_half_width, landing_range,
    landing_sd)

HERE = Path(__file__).parent


def test_bucket_boundaries():
    assert landing_sd(0) == 4.08
    assert landing_sd(6) == 4.08
    assert landing_sd(7) == 3.87
    assert landing_sd(9) == 3.87
    assert landing_sd(10) == 3.21
    assert landing_sd(12) == 3.21
    assert landing_sd(13) == 2.77
    assert landing_sd(16) == 2.77
    assert landing_sd(17) == 1.98
    assert landing_sd(21) == 1.98
    assert landing_sd(22) == 1.28
    assert landing_sd(35) == 1.28
    assert landing_sd("11") == 3.21
    print("test_bucket_boundaries passed")


def test_half_width_math():
    assert math.isclose(landing_half_width(11), Z_80 * 3.21)
    low, high, half = landing_range(45.7, 11)
    assert math.isclose(half, 4.1138, abs_tol=0.001)
    assert math.isclose(low, 41.5862, abs_tol=0.001)
    assert math.isclose(high, 49.8138, abs_tol=0.001)
    print("test_half_width_math passed")


def test_format_known_example():
    text = format_landing_range(45.7, 11)
    assert text == ("Net +45.7 ±4.1 · 80% end-of-season "
                    "landing range +41.6 to +49.8"), text
    assert format_landing_range("45.7", "11") == text
    # Negative Net keeps signs on both ends of the range.
    assert format_landing_range(-10.0, 22) == (
        "Net -10.0 ±1.6 · 80% end-of-season landing range "
        "-11.6 to -8.4")
    print("test_format_known_example passed")


def test_missing_or_invalid_omits():
    for net, gp in [(45.7, None), (45.7, ""), (45.7, "x"),
                    (45.7, -1), (None, 11), ("", 11),
                    ("x", 11), (float("nan"), 11),
                    (45.7, float("inf"))]:
        assert format_landing_range(net, gp) == "", (net, gp)
        assert landing_range(net, gp) is None, (net, gp)
    print("test_missing_or_invalid_omits passed")


def test_hero_wiring_in_build_page():
    # build_page.py cannot be imported in CI (module level
    # loads local games files), so check the wiring in source:
    # hero uses the formatter, How to read explains it, and
    # the main ratings table does not carry it.
    src = (HERE / "build_page.py").read_text()
    assert "from landing_range import format_landing_range" in src
    hero = src[src.index("def _hero_html"):]
    hero = hero[:hero.index("\n\n\ndef _bankroll_chart_html")]
    assert 'format_landing_range(r.get("net"), r.get("gp"))' in hero
    assert "80% end-of-season landing range" in (
        HERE / "landing_range.py").read_text()
    assert "not a confidence interval for" in hero
    how = src[src.index("def _how_to_read_html"):]
    how = how[:how.index("\n\ndef _write_page")]
    assert "<strong>Net landing range</strong>" in how
    assert "Completed" in how and "seasons do not show one" in how
    print("test_hero_wiring_in_build_page passed")


if __name__ == "__main__":
    test_bucket_boundaries()
    test_half_width_math()
    test_format_known_example()
    test_missing_or_invalid_omits()
    test_hero_wiring_in_build_page()
    print("all landing range tests passed")
