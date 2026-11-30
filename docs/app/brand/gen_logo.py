"""Generate the logo SVGs for the Harman head-unit projects.

One family with Iris-AirASIX: a round mark (a segmented ring in the project's
colours around a dark centre holding a white symbol) and a lockup (the mark,
a gradient word and a small letter-spaced line under it). Theme-neutral: no
background, so it reads on light and dark pages alike.

    python gen_logo.py <project> <out-dir>     project: toolkit | forge | explorer
    -> <out-dir>/mark.svg, logo.svg
"""
import math
import sys
from pathlib import Path

INK = "#0f172a"          # the dark centre, as Iris's pupil
SUB = "#7c8aa0"          # the small line under the word, as Iris
FONT = "'Segoe UI', 'Inter', 'Helvetica Neue', Arial, sans-serif"

PROJECTS = {
    # The ring colours come from each web page's own palette.
    "toolkit": {
        "name": "MMI3G-Toolkit", "word": "Toolkit", "sub": "MMI·3G",
        "ring": ["#9b1530", "#ae1934", "#c41e3a", "#d2324f", "#e0475f", "#e8687d", "#f08a9c",
                 "#e8687d", "#e0475f", "#d2324f", "#c41e3a", "#ae1934"],
        "word_from": "#c41e3a", "word_to": "#f08a9c",
    },
    "forge": {
        "name": "PCM-Forge", "word": "Forge", "sub": "PCM·3.1",
        "ring": ["#c8a44e", "#e8c85e", "#f5b83d", "#f59e0b", "#ea7b1c", "#d9a441"],
        "word_from": "#c8a44e", "word_to": "#f59e0b",
    },
    "explorer": {
        "name": "PCM-Explorer", "word": "Explorer", "sub": "PCM·MMI",
        "ring": ["#2563eb", "#3b82f6", "#4d94ff", "#38bdf8", "#0ea5e9", "#6366f1"],
        "word_from": "#2563eb", "word_to": "#38bdf8",
    },
}


def _pt(cx, cy, r, deg):
    a = math.radians(deg)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def ring(cx, cy, R, r, colours, gap_deg, start_deg):
    """Annular sectors, one per colour, with a small gap between them."""
    out = []
    n = len(colours)
    step = 360 / n
    for i, c in enumerate(colours):
        a = start_deg + i * step + gap_deg / 2
        b = start_deg + (i + 1) * step - gap_deg / 2
        large = 1 if b - a > 180 else 0
        o1, o2 = _pt(cx, cy, R, a), _pt(cx, cy, R, b)
        i1, i2 = _pt(cx, cy, r, a), _pt(cx, cy, r, b)
        out.append(
            f'<path d="M{o1[0]:.2f},{o1[1]:.2f} A{R},{R} 0 {large} 1 {o2[0]:.2f},{o2[1]:.2f} '
            f'L{i2[0]:.2f},{i2[1]:.2f} A{r},{r} 0 {large} 0 {i1[0]:.2f},{i1[1]:.2f} Z" fill="{c}"/>')
    return out


def mark(project):
    """SVG elements of the mark, drawn in a 200 x 200 box."""
    p = PROJECTS[project]
    if project == "toolkit":
        # The MMI rotary knob: a ridged rim (twelve segments), a dark knob
        # face, a white dial and its pointer.
        out = ring(100, 100, 88, 60, p["ring"], 5, -105)
        out += [f'<circle cx="100" cy="100" r="54" fill="{INK}"/>',
                '<circle cx="100" cy="100" r="32" fill="none" stroke="#ffffff" stroke-width="6"/>',
                '<line x1="100" y1="76" x2="100" y2="94" stroke="#f08a9c" stroke-width="8" stroke-linecap="round"/>']
    elif project == "forge":
        # Six ring segments like a forge's glow; a white anvil and sparks.
        out = ring(100, 100, 88, 58, p["ring"], 6, -90)
        out += [f'<circle cx="100" cy="100" r="54" fill="{INK}"/>',
                '<g transform="translate(100,112) scale(0.56) translate(-89,-99)">'
                '<path d="M32 72 L146 72 L146 90 L120 90 Q108 98 111 112 L126 112 L126 126 L54 126 L54 112 L69 112 '
                'Q72 98 60 90 L50 90 Q37 86 32 72 Z" fill="#ffffff"/>'
                '<g stroke="#e8c85e" stroke-width="9" stroke-linecap="round">'
                '<line x1="114" y1="54" x2="128" y2="32"/><line x1="98" y1="50" x2="98" y2="24"/>'
                '<line x1="82" y1="54" x2="68" y2="32"/></g></g>']
    else:
        # A lens over disk platters: the ring is the lens rim, with a handle.
        cx = cy = 88
        out = [f'<line x1="{cx + 70 * 0.7071:.2f}" y1="{cy + 70 * 0.7071:.2f}" x2="184" y2="184" '
               f'stroke="{p["ring"][0]}" stroke-width="20" stroke-linecap="round"/>']
        out += ring(cx, cy, 78, 52, p["ring"], 6, -90)
        out += [f'<circle cx="{cx}" cy="{cy}" r="48" fill="{INK}"/>',
                f'<circle cx="{cx}" cy="{cy}" r="32" fill="none" stroke="#7dd3fc" stroke-width="4"/>',
                f'<circle cx="{cx}" cy="{cy}" r="19" fill="none" stroke="#7dd3fc" stroke-width="4"/>',
                f'<circle cx="{cx}" cy="{cy}" r="6" fill="#ffffff"/>']
    return out


def mark_svg(project):
    name = PROJECTS[project]["name"]
    body = "\n  ".join(mark(project))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" width="200" height="200" '
            f'role="img" aria-label="{name}">\n  <title>{name}</title>\n  {body}\n</svg>\n')


def logo_svg(project):
    p = PROJECTS[project]
    width = 230 + int(len(p["word"]) * 50) + 20
    body = "\n  ".join(mark(project))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 200" width="{width}" height="200" '
        f'role="img" aria-label="{p["name"]}">\n  <title>{p["name"]}</title>\n'
        f'  <defs><linearGradient id="wm" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="{p["word_from"]}"/>'
        f'<stop offset="1" stop-color="{p["word_to"]}"/></linearGradient></defs>\n'
        f'  {body}\n'
        f'  <text x="220" y="104" font-family="{FONT}" font-size="92" font-weight="700" letter-spacing="-2" fill="url(#wm)">{p["word"]}</text>\n'
        f'  <text x="224" y="154" font-family="{FONT}" font-size="38" font-weight="400" letter-spacing="6" fill="{SUB}">{p["sub"]}</text>\n'
        '</svg>\n')


if __name__ == "__main__":
    project, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    (out / "mark.svg").write_text(mark_svg(project), encoding="utf-8", newline="\n")
    (out / "logo.svg").write_text(logo_svg(project), encoding="utf-8", newline="\n")
