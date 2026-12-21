"""Contrast audit for the single TRAKKART theme (§12 E5).

Parses nothing by eye: every (fg, bg) pair below must exist verbatim in
`app/ui/theme.qss` (the test enforces it) and meet its WCAG 2.1 minimum.
Run: `python tools/audit/audit_contrast.py` (exit 1 on any miss).
"""

from __future__ import annotations

# (foreground, background, usage, minimum ratio)
PAIRS: tuple[tuple[str, str, str, float], ...] = (
    ("#E5E5E5", "#151617", "primary text on app bg", 4.5),
    ("#E5E5E5", "#1C1D1F", "primary text on panels", 4.5),
    ("#E5E5E5", "#202124", "primary text on inputs", 4.5),
    ("#92959A", "#151617", "dim text on app bg", 4.5),
    ("#92959A", "#1C1D1F", "dim text on panels", 4.5),
    ("#92959A", "#202124", "dim text on inputs", 4.5),
    ("#B8BBC0", "#151617", "faint text", 4.5),
    ("#C9CBCE", "#151617", "faint text (bright)", 4.5),
    ("#6B6E73", "#1C1D1F", "disabled text on panels", 3.0),
    ("#6B6E73", "#202124", "disabled text on inputs", 3.0),
    ("#F5A623", "#151617", "accent on app bg", 4.5),
    ("#F5A623", "#202124", "accent on inputs", 4.5),
    ("#161617", "#F5A623", "selection text on accent", 4.5),
    ("#92959A", "#202124", "subtitleLabel on inputs", 4.5),
)


def _lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hexcolor: str) -> float:
    """Relative luminance of a #rrggbb color (WCAG 2.1)."""
    h = hexcolor.strip().lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def ratio(fg: str, bg: str) -> float:
    """WCAG 2.1 contrast ratio between two #rrggbb colors."""
    a, b = luminance(fg), luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def audit(qss: str) -> list[str]:
    """Human-readable failures (empty = the theme passes)."""
    problems = []
    for fg, bg, use, minimum in PAIRS:
        if fg.lower() not in qss.lower() or bg.lower() not in qss.lower():
            problems.append(f"token drift: {use} ({fg}/{bg}) not in theme.qss")
            continue
        got = ratio(fg, bg)
        if got < minimum:
            problems.append(f"contrast {got:.2f} < {minimum}: {use} ({fg}/{bg})")
    return problems


if __name__ == "__main__":
    from pathlib import Path

    text = Path("app/ui/theme.qss").read_text(encoding="utf-8")
    for fg, bg, use, minimum in PAIRS:
        print(f"{ratio(fg, bg):.2f} (min {minimum})  {use}  {fg}/{bg}")
    fails = audit(text)
    if fails:
        print("\nFAIL:")
        for line in fails:
            print(f"  - {line}")
        raise SystemExit(1)
    print("\nTheme contrast: all pairs pass.")
