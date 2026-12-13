"""Exact point maps for the grid chapter. Run this file to rebuild its diagram."""
from fractions import Fraction as F
from pathlib import Path

FIGURE = Path(__file__).parent / "results" / "grid.svg"


def transfer(point, side, new_side, *, warp=False):
    """Aligned coordinates measured from the first corner. Both sides are positive rationals."""
    if side <= 0 or new_side <= 0:
        raise ValueError("cell sides must be positive")
    x, y = point
    col, u = divmod(F(x) / side, 1)
    row, v = divmod(F(y) / side, 1)
    return (new_side * (col + (u * u if warp else u)), new_side * (row + v))


def diagram():
    width = 228
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 382" role="img" aria-labelledby="title description">',
        '<title id="title">Two ways to transfer a circle within a square</title>',
        '<desc id="description">The left transfer keeps the centre mark at one half. '
        'Squaring the horizontal fraction moves it to one quarter in the right transfer.</desc>',
        '<rect width="720" height="382" fill="#faf7ef"/>',
        '<g font-family="Georgia, serif" fill="#172f3a">',
        '<text x="34" y="34" font-size="21">One cell, two rules for placing a mark</text>',
        '<path d="M34 50H686" stroke="#bdb6a4"/>',
    ]
    # Rational parametrisation of a circle, reflected about its horizontal diameter.
    arc = []
    for k in range(129):
        a, b = 128 - k, k
        arc.append((F(a*a, a*a + b*b), F(1, 2) - F(a*b, a*a + b*b)))
    circle = arc + [(x, 1-y) for x, y in reversed(arc)]
    for left, warp, heading in [(66, False, "Preserve the fractions"), (426, True, "Square the horizontal fraction")]:
        def mapped(point):
            return transfer(point, 1, width, warp=warp)
        points = " ".join("%.2f,%.2f" % mapped(p) for p in circle)
        mid, _ = mapped((F(1, 2), 0))
        svg.extend([
            f'<g transform="translate({left} 96)">',
            f'<text x="114" y="-18" font-size="16" text-anchor="middle">{heading}</text>',
            '<rect width="228" height="228" stroke="#556b70" fill="white"/>',
            f'<polygon points="{points}" fill="#d9eae5" stroke="#18594f" stroke-width="2.5"/>',
            '<path d="M114 0V228" stroke="#889894" stroke-dasharray="4 5"/>',
            f'<path d="M0 114H{mid}" stroke="#c05428" stroke-width="4"/>',
            f'<path d="M{mid} 114H228" stroke="#214b70" stroke-width="4"/>',
            f'<circle cx="{mid}" cy="114" r="5" fill="#172f3a"/>',
            '<g text-anchor="middle" font-family="monospace" font-size="15">',
            f'<text x="{mid}" y="99">B</text>',
            f'<text x="{float(mid/2)}" y="141">{mid/width}</text>',
            f'<text x="{float((width+mid)/2)}" y="141">{1-mid/width}</text>',
            '<text x="-15" y="119">A</text><text x="243" y="119">C</text>',
            '</g></g>',
        ])
    return "\n".join(svg + ["</g></svg>", ""])


if __name__ == "__main__":
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    FIGURE.write_text(diagram(), encoding="utf-8", newline="\n")
