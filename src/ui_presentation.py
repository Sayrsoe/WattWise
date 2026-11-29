"""Formatting for the recorded AI outputs. This module does not run a solver."""

from html import escape
from string import punctuation

from .calculator import decimal_text


TRACE_COLORS = {
    "generated": "#243A68",
    "popped": "#513A76",
    "expanded": "#344258",
    "rejected": "#883F52",
    "ancestor": "#30374C",
}
PATH_COLOR = "#B7FF78"
PRIORITY = {
    "A*": "g + h",
    "UCS": "g",
    "GBFS": "h",
    "BFS": "depth",
    "DFS": "−depth",
}


def table_text(value):
    """Make model values literal, even when they contain Markdown or line endings."""
    if value is None:
        return "—"
    return "".join(f"&#{ord(c)};" if c in punctuation else c
                   for c in " ".join(str(value).splitlines()))


def thb(micro):
    """Display exact micro-THB amounts and retain precision below one satang."""
    if micro is None:
        return None
    sign = "−" if micro < 0 else ""
    value = abs(micro)
    return sign + decimal_text(value, 1_000_000, 2 if value % 10_000 == 0 else 6)


def node_id(prefix):
    return "root" if not prefix else ".".join(map(str, prefix))


def proof_lines(node, indent="", pointer=""):
    yield f"{indent}{pointer}{node.label} [{node.status}]   {node.detail}"
    if node.children:
        branch = "OR · rule alternatives" if node.detail == "Alternative rule branches" else "AND · required premises"
        stem = indent + ("   " if pointer == "└─ " else "│  " if pointer else "")
        yield f"{stem}{branch}"
        for i, child in enumerate(node.children):
            yield from proof_lines(child, stem, "└─ " if i == len(node.children)-1 else "├─ ")


def tree_svg(events, path):
    """Render recorded nodes and parents with a bounded viewport."""
    latest = {event.prefix: event for event in events}
    focus = list(dict.fromkeys(e.prefix for e in reversed(events)))[:10]
    nodes = {p[:i] for p in focus for i in range(len(p)+1)}
    nodes.update(path)
    levels = {}
    for p in sorted(nodes):
        levels.setdefault(len(p), []).append(p)

    width = 800
    height = max(178, 56 * max(map(len, levels.values())))
    positions = {
        p: (76 + depth * 162, (i + .5) * height / len(group))
        for depth, group in levels.items() for i, p in enumerate(group)
    }
    shapes = []
    for p, (x, y) in positions.items():
        if p:
            px, py = positions[p[:-1]]
            shapes.append(f'<line x1="{px + 63}" y1="{py}" x2="{x - 63}" y2="{y}" stroke="#7383AB" stroke-width="2"/>')
    for p, (x, y) in positions.items():
        kind = latest[p].kind if p in latest else "ancestor"
        outline = PATH_COLOR if p in path else "#FFFFFF" if p == events[-1].prefix else "#687592"
        fill = PATH_COLOR if p in path else TRACE_COLORS[kind]
        text_color = "#080808" if p in path else "#FFFFFF"
        label = "returned path" if p in path else kind
        shapes.append(f'<rect x="{x-63}" y="{y-22}" width="126" height="44" rx="8" fill="{fill}" stroke="{outline}"/>')
        for line, dy, font_size in ((node_id(p), -2, 16), (label, 14, 12)):
            shapes.append(f'<text x="{x}" y="{y+dy}" text-anchor="middle" fill="{text_color}" '
                          f'font-size="{font_size}" font-family="sans-serif">{escape(line)}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}">' + "".join(shapes) + "</svg>")



def themed_timeline(svg):
    """Recolor the existing escaped timeline without changing any data or geometry."""
    for old, new in (("#102d31", "#1A1A1A"), ("#eff8f7", "#FFFFFF"),
                     ("#96abd3", "#A3A3A3"), ("#55d5ba", "#B7FF78"),
                     ("#f2c074", "#FFFFFF")):
        svg = svg.replace(f'fill="{old}"', f'fill="{new}"')
    return (svg.replace(">Blue: original</text>", ">Original (gray)</text>")
               .replace(">Teal: optimized</text>", ">Optimized (light green)</text>")
               .replace(">Amber: flexible power cap</text>", ">Flexible cap (white)</text>"))
