"""Drawings made on a phone. They arrive as lines, are checked here, and are shown as SVG images."""

SIZE = 400                      # the pad is SIZE x SIZE
COLORS = ["#1d1a2b", "#e5484d", "#2f6fed", "#2e9e5b", "#ff9f1a", "#8a5a3c", "#b05cd6", "#ffffff"]    # white rubs out
WIDTHS = [5, 18]
MAX_STROKES = 600
MAX_POINTS = 4000


def clean_drawing(value):
    """The lines as [[colour, width, [x, y, x, y, ...]], ...], or None if this is not a drawing."""
    if not isinstance(value, list) or not 0 < len(value) <= MAX_STROKES:
        return None
    strokes, points = [], 0
    for stroke in value:
        if not isinstance(stroke, list) or len(stroke) != 3:
            return None
        color, width, line = stroke
        if type(color) is not int or not 0 <= color < len(COLORS) or type(width) is not int or not 0 <= width < len(WIDTHS):
            return None
        if not isinstance(line, list) or len(line) < 2 or len(line) % 2:
            return None
        points += len(line) // 2
        if points > MAX_POINTS or any(type(n) is not int or not 0 <= n <= SIZE for n in line):
            return None
        strokes.append([color, width, line])
    return strokes


def svg(strokes):
    paths = []
    for color, width, line in strokes:
        pairs = [f"{line[i]} {line[i + 1]}" for i in range(0, len(line), 2)]
        path = f"M{pairs[0]}" + ("L" + "L".join(pairs[1:]) if len(pairs) > 1 else "h.01")       # one point is a dot
        paths.append(f'<path d="{path}" stroke="{COLORS[color]}" stroke-width="{WIDTHS[width]}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE} {SIZE}"><rect width="{SIZE}" height="{SIZE}" fill="#fff"/>'
            f'<g fill="none" stroke-linecap="round" stroke-linejoin="round">{"".join(paths)}</g></svg>').encode()
