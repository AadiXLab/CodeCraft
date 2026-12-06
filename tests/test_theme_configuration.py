"""Regression checks for high-contrast, switchable CodeCraft themes."""
from __future__ import annotations

import tomllib
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    rgb = [int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)]
    linear = [channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4 for channel in rgb]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def load_theme() -> dict:
    path = PROJECT_ROOT / ".streamlit" / "config.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def test_both_light_and_dark_themes_are_defined():
    theme = load_theme()["theme"]
    assert theme["base"] == "light"
    assert theme["light"]["backgroundColor"]
    assert theme["dark"]["backgroundColor"]
    assert theme["light"]["sidebar"]["textColor"]
    assert theme["dark"]["sidebar"]["textColor"]


def test_main_text_has_wcag_aa_contrast_on_both_surfaces():
    theme = load_theme()["theme"]
    for mode in ("light", "dark"):
        colors = theme[mode]
        text = colors["textColor"]
        for surface in (colors["backgroundColor"], colors["secondaryBackgroundColor"]):
            assert _contrast(text, surface) >= 7.0


def test_sidebar_text_has_wcag_aa_contrast_on_both_surfaces():
    theme = load_theme()["theme"]
    for mode in ("light", "dark"):
        sidebar = theme[mode]["sidebar"]
        for surface in (sidebar["backgroundColor"], sidebar["secondaryBackgroundColor"]):
            assert _contrast(sidebar["textColor"], surface) >= 7.0


def test_primary_button_text_has_wcag_aa_contrast():
    theme = load_theme()["theme"]
    for mode in ("light", "dark"):
        assert _contrast("#FFFFFF", theme[mode]["primaryColor"]) >= 4.5
        assert _contrast("#FFFFFF", theme[mode]["sidebar"]["primaryColor"]) >= 4.5


def test_ui_uses_theme_inherited_text_and_has_overview_workspace():
    source = (PROJECT_ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    assert '"Overview"' in source
    assert "cc-brand-name { font-size" in source
    assert ".cc-brand-name { color:#fff" not in source
    assert "div[data-testid=\"stExpander\"] { background:#fff" not in source
