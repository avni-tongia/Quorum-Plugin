"""One face per panel member, drawn as inline SVG so the page needs no images.
Each differs in hair, accessory and colour, so it can be recognised without
reading the name: glasses and a bun, a white beard, a raised eyebrow, goggles,
a magnifying glass, a headset.
"""

from html import escape

INK = "#1c1917"


def _dot(x, y, r, fill=INK) -> str:
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>'


def _line(d, colour=INK, width=1.8) -> str:
    return f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'


def _eyes() -> str:
    return _dot(26.5, 28.5, 1.9) + _dot(37.5, 28.5, 1.9)


def _person(bg, skin, shade, shirt, behind="", front="") -> str:
    """Background, hair behind, shoulders, neck and head; then everything that makes them who they are."""
    return (f'<circle cx="32" cy="32" r="32" fill="{bg}"/>{behind}'
            f'<path d="M8.8 54Q15 43 32 43t23.2 11a32 32 0 0 1-46.4 0Z" fill="{shirt}"/>'
            f'<path d="M27 37h10v8q-5 4-10 0Z" fill="{shade}"/>'
            f'{_dot(19.2, 29, 3, skin)}{_dot(44.8, 29, 3, skin)}<ellipse cx="32" cy="27.5" rx="13" ry="14.5" fill="{skin}"/>{front}')


FACES = {
    # a bun and big round glasses
    "lexi": _person(
        "#ede9fe", "#f2c8a4", "#dfab85", "#7c3aed",
        behind=_dot(32, 10, 7, "#3b2314"),
        front='<path d="M18.5 28Q17 12.5 32 12.5T45.500 28q-3-8-9-10-6 6-18 10Z" fill="#3b2314"/>'
              + '<g fill="#fff" fill-opacity=".35" stroke="#4c1d95" stroke-width="1.8"><circle cx="26" cy="29" r="5.2"/><circle cx="38" cy="29" r="5.2"/></g>'
              + _line("M31.2 28.500h1.600", "#4c1d95") + _eyes() + _line("M28 36.500q4 3 8 0")),
    # white hair, white brows and a full beard
    "sage": _person(
        "#cffafe", "#b97f56", "#9c6844", "#0e7490",
        front='<path d="M19.500 30q-4-17 12.500-17T44.500 30l-3-9q-9-5-19 0Z" fill="#f1f5f9"/>'
              + '<path d="M19.500 31q1 17 12.500 18 11.500-1 12.500-18-3 7-7 6-5.500-3-11 0-4 1-7-6Z" fill="#f1f5f9"/>'
              + _line("M22.500 24q3.500-2.500 7.500 0M34 24q4-2.500 7.500 0", "#f8fafc", 2.600)
              + _eyes() + _line("M29 39.500q3 2 6 0")),
    # swept red hair, one eyebrow raised, a dark turtleneck
    "flint": _person(
        "#fee2e2", "#eab793", "#d39a76", "#7f1d1d",
        front='<path d="M26 41h12v5q-6 3-12 0Z" fill="#7f1d1d"/>'
              + '<path d="M19 27q-5-15 9-17l-2 3q9-8 17-1l-3 1q8 4 5 15-2-8-7-10-8 6-19 9Z" fill="#c2410c"/>'
              + _line("M22.500 24.500l8 1.500M34 22.500q4-3.500 8-1", "#7c2d12", 2.200)
              + _eyes() + _line("M28 36.500q5 1 9-2.500")),
    # curly hair, goggles pushed up, a wide grin
    "tinker": _person(
        "#d1fae5", "#8a5636", "#734529", "#047857",
        behind="".join(_dot(x, y, 7, "#17110d") for x, y in ((21, 19), (25, 12), (33, 10), (41, 13), (44, 21), (18, 27), (46, 28))),
        front="".join(_dot(x, y, 4.2, "#17110d") for x, y in ((23, 16), (29, 14), (36, 14), (42, 18)))
              + _line("M18.500 19.500h27", "#064e3b", 3)
              + '<g fill="#a7f3d0" stroke="#064e3b" stroke-width="2.2"><circle cx="26" cy="19" r="4.8"/><circle cx="38" cy="19" r="4.8"/></g>'
              + _eyes() + '<path d="M26 34.500q6 8 12 0Z" fill="#fff" stroke="#3b2012" stroke-width="1.2"/>'
              + _line("M18 47l5 12M46 47l-5 12", "#a7f3d0", 3)),
    # a straight bob and a magnifying glass up to one eye
    "verity": _person(
        "#fef3c7", "#f6d3b8", "#e3b597", "#b45309",
        behind='<path d="M16 42q-5-32 16-31 21-1 16 31-6 3-9-1V25H25v16q-3 4-9 1Z" fill="#292524"/>',
        front='<path d="M19 24q0-13 13-13t13 13q-13-1-18-7-2 5-8 7Z" fill="#292524"/>'
              + _dot(26, 28.5, 1.9) + _line("M28 37q4 2.500 8 0")
              + '<circle cx="39" cy="29" r="7.500" fill="#fffbeb" fill-opacity=".75" stroke="#78350f" stroke-width="2.600"/>'
              + _dot(39, 29, 3.1) + _dot(40.2, 27.8, 1, "#fff") + _line("M44.500 34.500l8 10", "#78350f", 4)),
    # short hair and a headset: keeps everyone on track
    "orchestrator": _person(
        "#e5e7eb", "#d49a6f", "#b98058", "#111827",
        front='<path d="M19 26q-3-15 13-15t13 15l-4-7q-10 3-18 0Z" fill="#44403c"/>'
              + _eyes() + _line("M28 36q4 3 8 0")
              + _line("M18.500 28q-1-20 13.500-20t13.500 20", "#f43f5e", 2.600)
              + '<g fill="#f43f5e"><rect x="15.500" y="25" width="6" height="10" rx="3"/><rect x="42.500" y="25" width="6" height="10" rx="3"/></g>'
              + _line("M18.500 35q1 8 10 7", "#f43f5e", 2) + _dot(29.5, 42, 2.2, "#f43f5e")),
    # a beret, a pen behind the ear: the one who writes it up
    "quill": _person(
        "#dbeafe", "#c68642", "#a86d32", "#1d4ed8",
        behind='<path d="M16.500 38q-3-19 15.500-22 18.500 3 15.500 22-6 2-8.500-3V25H25v10q-2.500 5-8.500 3Z" fill="#5b3a29"/>',
        front='<path d="M16 22q1-14 17-13 12 1 15 12-16-5-32 1Z" fill="#1e3a8a"/>' + _dot(35, 8.500, 2.200, "#1e3a8a")
              + _eyes() + _line("M28 36q4 3 8 0") + _line("M46 26l8-13", "#92400e", 2.400) + '<path d="M54 13l3-4.500-5 2Z" fill="#fbbf24"/>'),
    "you": ('<circle cx="32" cy="32" r="32" fill="#e0e7ff"/>' + _dot(32, 24, 11.5, "#4f46e5")
            + '<path d="M8.8 54Q15 40 32 40t23.2 14a32 32 0 0 1-46.4 0Z" fill="#4f46e5"/>'),
}

# the drawings once, referenced everywhere they appear
SPRITE = ('<svg width="0" height="0" style="position:absolute" aria-hidden="true">'
          + "".join(f'<symbol id="av-{name}" viewBox="0 0 64 64">{art}</symbol>' for name, art in FACES.items())
          + "</svg>")


def sprite_file() -> str:
    """The same drawings as a standalone file, for pages that load them with <use href="/avatars.svg#av-lexi">."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0">'
            + "".join(f'<symbol id="av-{name}" viewBox="0 0 64 64">{art}</symbol>' for name, art in FACES.items()) + "</svg>")


def key(name) -> str:
    words = str(name or "").split()
    return words[0].strip(",:()").lower() if words else ""


def avatar(name, css: str = "av") -> str:
    """The face of a panel member, or an initial for anyone without one."""
    who = key(name)
    if who not in FACES:
        return f'<div class="{css} initial">{escape((who[:1] or "?").upper())}</div>'
    return (f'<svg class="{css}" role="img" aria-label="{escape(who.capitalize())}" viewBox="0 0 64 64">'
            f'<use href="#av-{who}"/></svg>')
