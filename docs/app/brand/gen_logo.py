"""Generate the logo SVGs for the Harman head-unit projects.

The layout follows Iris-AirASIX: a lockup of the mark, a gradient word and a
small letter-spaced line under it. The marks are line art in each web page's
own colours with no background, so they read on light and dark pages alike.

    python gen_logo.py <project> <out-dir>     project: toolkit | forge | explorer
    -> <out-dir>/mark.svg, logo.svg
"""
import sys
from pathlib import Path

SUB = "#7c8aa0"          # the small line under the word, as Iris
FONT = "'Segoe UI', 'Inter', 'Helvetica Neue', Arial, sans-serif"

PROJECTS = {
    # The colours come from each web page's own palette.
    "toolkit": {
        "name": "MMI3G-Toolkit", "word": "Toolkit", "sub": "MMI·3G",
        "word_from": "#c41e3a", "word_to": "#f08a9c",
    },
    "forge": {
        "name": "PCM-Forge", "word": "Forge", "sub": "PCM·3.1",
        "word_from": "#c8a44e", "word_to": "#f59e0b",
    },
    "explorer": {
        "name": "PCM-Explorer", "word": "Explorer", "sub": "PCM·MMI",
        "word_from": "#2563eb", "word_to": "#38bdf8",
    },
}


def mark(project):
    """SVG elements of the mark: line art in the project's colours on no
    background, drawn in a 180 x 180 box and centred in 200 x 200."""
    out = ['<g transform="translate(10,10)">']
    if project == "toolkit":
        # The MMI rotary knob, with the four soft keys at its corners.
        out += ['<g fill="#c41e3a">'
                '<rect x="12" y="14" width="30" height="10" rx="4"/><rect x="138" y="14" width="30" height="10" rx="4"/>'
                '<rect x="12" y="156" width="30" height="10" rx="4"/><rect x="138" y="156" width="30" height="10" rx="4"/></g>',
                '<circle cx="90" cy="90" r="52" fill="none" stroke="#c41e3a" stroke-width="10"/>',
                '<circle cx="90" cy="90" r="34" fill="#e0475f"/>',
                '<line x1="90" y1="66" x2="90" y2="82" stroke="#ffffff" stroke-width="8" stroke-linecap="round"/>']
    elif project == "forge":
        # An anvil with sparks.
        out += ['<path d="M24 78 L156 78 L156 98 L126 98 Q112 107 116 123 L133 123 L133 139 L49 139 L49 123 L66 123 '
                'Q70 107 56 98 L44 98 Q29 94 24 78 Z" fill="#c8a44e"/>',
                '<g stroke="#f59e0b" stroke-width="7" stroke-linecap="round">'
                '<line x1="118" y1="58" x2="134" y2="34"/><line x1="100" y1="54" x2="100" y2="26"/>'
                '<line x1="82" y1="58" x2="66" y2="34"/></g>']
    else:
        # Disk platters under a magnifying lens.
        out += ['<line x1="112" y1="112" x2="160" y2="160" stroke="#2563eb" stroke-width="16" stroke-linecap="round"/>',
                '<circle cx="76" cy="76" r="54" fill="none" stroke="#2563eb" stroke-width="10"/>',
                '<circle cx="76" cy="76" r="34" fill="none" stroke="#38bdf8" stroke-width="5"/>',
                '<circle cx="76" cy="76" r="18" fill="none" stroke="#38bdf8" stroke-width="5"/>',
                '<circle cx="76" cy="76" r="6" fill="#38bdf8"/>']
    return out + ['</g>']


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
