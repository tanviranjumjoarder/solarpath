"""Draw the one-picture summary of SolarPath, as a still (report) and an animated SVG (README).

    python tools/build_figures.py          # writes docs/figures/solarpath_at_a_glance.svg and solarpath_explainer.svg

Three panels read left to right: the problem, what SolarPath does, who decides. The band underneath is the
architecture. Every claim matches the report: five document types, RP-1.0 with 14 rules, the P12 arithmetic
example, AI that only suggests, a reviewer who accepts, a hashed report, nothing sent to FPL.
"""
from __future__ import annotations

from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures"
W, H = 1200, 720
INK, MUTED, DEEP, BRAND = "#18211f", "#56635f", "#0c3a30", "#0f5c4a"
RED, RED_SOFT, RED_LINE = "#b8372b", "#fdf1ef", "#efc8c1"
GREEN_SOFT, GREEN_LINE = "#eef6f2", "#cde2d8"
AMBER, AMBER_SOFT, AMBER_LINE = "#b45a07", "#fff6ea", "#f0d6b0"
FONT = "Helvetica Neue, Helvetica, Arial, sans-serif"

# Reveal order for the animated version: (group id, second it appears)
STEPS = [("head", 0.0), ("p1", 0.6), ("p1docs", 1.2), ("p1bad", 2.4), ("p1text", 3.2), ("a1", 4.6), ("p2", 4.8),
         ("p2a", 5.4), ("p2b", 6.6), ("p2flags", 7.4), ("p2c", 8.8), ("a2", 10.0), ("p3", 10.2), ("p3stamp", 11.0),
         ("p3text", 11.8), ("band", 13.2)]
LOOP = 22.0


def t(x, y, s, size=15, weight=400, fill=INK, anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}" {extra}>{escape(s)}</text>')


def page(x, y, w=86, h=108, stroke="#9aa8a3", fill="#fff", dashed=False, label="", lines=3):
    f = 18
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    out = [f'<path d="M{x} {y} h{w - f} l{f} {f} v{h - f} h{-w} z" fill="{fill}" stroke="{stroke}" '
           f'stroke-width="2"{dash}/>',
           f'<path d="M{x + w - f} {y} v{f} h{f}" fill="none" stroke="{stroke}" stroke-width="2"{dash}/>']
    for i in range(lines):
        out.append(f'<rect x="{x + 12}" y="{y + 30 + i * 14}" width="{w - 30 - (i % 2) * 14}" height="5" rx="2.5" '
                   f'fill="#dfe6e3"/>')
    if label:
        out.append(t(x + w / 2, y + h + 20, label, 13, 600, MUTED, "middle"))
    return "".join(out)


def chip(x, y, s, color, soft, size=12.5):
    w = 18 + len(s) * size * 0.56
    return (f'<rect x="{x}" y="{y}" width="{w:.0f}" height="24" rx="12" fill="{soft}" stroke="{color}" '
            f'stroke-width="1.2"/><circle cx="{x + 12}" cy="{y + 12}" r="4" fill="{color}"/>'
            + t(x + 22, y + 16.5, s, size, 600, color))


def badge(cx, cy, n, color):
    return (f'<circle cx="{cx}" cy="{cy}" r="15" fill="{color}"/>'
            + t(cx, cy + 5.5, n, 16, 700, "#fff", "middle"))


def arrow(x1, x2, y):
    return (f'<circle cx="{(x1 + x2) / 2}" cy="{y}" r="17" fill="#fff" stroke="{GREEN_LINE}" stroke-width="2"/>'
            f'<path d="M{(x1 + x2) / 2 - 5} {y - 7} l8 7 l-8 7" fill="none" stroke="{BRAND}" stroke-width="3" '
            f'stroke-linecap="round" stroke-linejoin="round"/>')


def group(gid, body, anim):
    """anim: False (still), True (self-running CSS), "video" (hidden until a timeline script reveals it)."""
    cls = ' class="v"' if anim == "video" else (f' class="a {gid}"' if anim else "")
    return f'<g id="{gid}"{cls}>{body}</g>'


def build(anim: bool | str) -> str:
    g = []
    # header
    g.append(group("head", t(40, 50, "SolarPath", 32, 800, DEEP)
                   + t(212, 50, "checks a solar installer’s papers before they go to FPL", 19, 400, MUTED), anim))

    # 1 the problem
    p1 = [f'<rect x="30" y="80" width="360" height="460" rx="18" fill="{RED_SOFT}" stroke="{RED_LINE}" '
          'stroke-width="1.5"/>', badge(60, 114, "1", RED), t(85, 120, "The problem", 21, 700, INK)]
    g.append(group("p1", "".join(p1), anim))
    docs = [page(52, 150, label="Application"), page(160, 150, label="Equipment", lines=2),
            page(268, 150, label="System sheet"), page(106, 296, label="Handoff"),
            page(214, 296, stroke=RED, fill="#fff8f6", dashed=True, label="Permit", lines=0)]
    g.append(group("p1docs", "".join(docs), anim))
    bad = [t(203, 206, "22 × 400 W", 13, 700, RED, "middle"), t(311, 206, "8.00 kW", 13, 700, RED, "middle"),
           f'<circle cx="257" cy="232" r="14" fill="{RED}"/>' + t(257, 238.5, "≠", 19, 700, "#fff", "middle"),
           t(257, 365, "?", 40, 700, RED, "middle"), t(257, 386, "missing", 12, 700, RED, "middle")]
    g.append(group("p1bad", "".join(bad), anim))
    g.append(group("p1text", t(52, 455, "Five papers must agree.", 17, 700, INK)
                   + t(52, 480, "One missing, or two that disagree, and", 14.5, 400, MUTED)
                   + t(52, 501, "FPL can send the application back.", 14.5, 400, MUTED)
                   + t(52, 522, "Today a coordinator checks it by hand.", 14.5, 400, MUTED), anim))
    g.append(group("a1", arrow(390, 420, 310), anim))

    # 2 what SolarPath does
    p2 = [f'<rect x="420" y="80" width="430" height="460" rx="18" fill="{GREEN_SOFT}" stroke="{GREEN_LINE}" '
          'stroke-width="1.5"/>', badge(450, 114, "2", BRAND), t(475, 120, "What SolarPath does", 21, 700, INK)]
    g.append(group("p2", "".join(p2), anim))
    read = [page(444, 152, w=58, h=72, lines=3),
            '<rect x="452" y="186" width="34" height="8" rx="3" fill="#f6d77a"/>',
            f'<circle cx="497" cy="210" r="15" fill="none" stroke="{BRAND}" stroke-width="4"/>',
            f'<path d="M507 221 l12 12" stroke="{BRAND}" stroke-width="5" stroke-linecap="round"/>',
            t(538, 178, "Reads every value", 17, 700, INK),
            t(538, 200, "and keeps the page it came from", 14.5, 400, MUTED)]
    g.append(group("p2a", "".join(read), anim))
    rules = [f'<rect x="446" y="262" width="56" height="70" rx="8" fill="#fff" stroke="{BRAND}" stroke-width="2.5"/>',
             f'<rect x="462" y="255" width="24" height="12" rx="4" fill="{BRAND}"/>']
    for i in range(3):
        rules.append(f'<path d="M455 {284 + i * 16} l5 5 l9 -9" fill="none" stroke="{BRAND}" stroke-width="3" '
                     'stroke-linecap="round" stroke-linejoin="round"/>'
                     f'<rect x="474" y="{283 + i * 16}" width="20" height="5" rx="2.5" fill="#cfdcd6"/>')
    rules += [t(538, 278, "Checks 14 written rules (RP-1.0)", 17, 700, INK)]
    g.append(group("p2b", "".join(rules), anim))
    g.append(group("p2flags", chip(538, 292, "Permit missing", RED, "#fff")
                   + chip(538, 322, "22 × 400 W = 8.8 kW, not 8.00", RED, "#fff")
                   + chip(538, 352, "Two addresses: keeps both", AMBER, "#fff"), anim))
    ai = ['<rect x="446" y="410" width="56" height="56" rx="14" fill="#fff" stroke="#6d4bd1" stroke-width="2.5"/>',
          t(474, 445, "AI", 19, 800, "#6d4bd1", "middle"),
          t(538, 426, "Optional AI only suggests", 17, 700, INK),
          t(538, 448, "Gemini or Claude may propose a value;", 14.5, 400, MUTED),
          t(538, 469, "it must be printed on the page it cites.", 14.5, 400, MUTED),
          t(538, 498, "Every gap gets an owner and a due date.", 14.5, 600, BRAND)]
    g.append(group("p2c", "".join(ai), anim))
    g.append(group("a2", arrow(850, 880, 310), anim))

    # 3 who decides
    p3 = [f'<rect x="880" y="80" width="290" height="460" rx="18" fill="{AMBER_SOFT}" stroke="{AMBER_LINE}" '
          'stroke-width="1.5"/>', badge(910, 114, "3", AMBER), t(935, 120, "A person decides", 21, 700, INK),
          f'<circle cx="952" cy="196" r="22" fill="{AMBER}"/>',
          f'<path d="M914 290 q0 -58 38 -58 q38 0 38 58 z" fill="{AMBER}"/>',
          page(1032, 166, w=96, h=122, lines=5)]
    g.append(group("p3", "".join(p3), anim))
    g.append(group("p3stamp", '<g transform="rotate(-12 1080 244)"><rect x="1036" y="226" width="90" height="34" '
                   'rx="6" fill="#fff" stroke="#1d7a4c" stroke-width="3"/>'
                   + t(1081, 250, "READY", 18, 800, "#1d7a4c", "middle") + "</g>"
                   + t(1080, 316, "sealed #a3f9…", 12, 600, MUTED, "middle"), anim))
    g.append(group("p3text", t(902, 360, "A reviewer checks the", 17, 700, INK)
                   + t(902, 382, "sources and accepts.", 17, 700, INK)
                   + t(902, 412, "SolarPath keeps a sealed", 14.5, 400, MUTED)
                   + t(902, 433, "report and never submits", 14.5, 400, MUTED)
                   + t(902, 454, "anything to FPL.", 14.5, 400, MUTED)
                   + t(902, 488, "If a paper changes later,", 14.5, 600, AMBER)
                   + t(902, 509, "the project goes back to review.", 14.5, 600, AMBER), anim))

    # architecture band
    band = [f'<rect x="30" y="562" width="1140" height="146" rx="18" fill="{DEEP}"/>',
            t(56, 592, "How it is built", 16, 700, "#ffffff")]
    boxes = [("Upload", "PDF checked, hashed"), ("Reader", "rules or optional AI"),
             ("Source check", "value is on its page"), ("Rules RP-1.0", "14 sourced checks"),
             ("Review + guard", "a person accepts"), ("Sealed report", "hashed PDF, kept")]
    bw, gap = 160, 25
    x = (W - 6 * bw - 5 * gap) / 2
    for i, (a, b) in enumerate(boxes):
        bx = x + i * (bw + gap)
        band.append(f'<rect x="{bx}" y="606" width="{bw}" height="56" rx="10" fill="#14493d" stroke="#3f7d69" '
                    'stroke-width="1.5"/>' + t(bx + bw / 2, 629, a, 15, 700, "#ffffff", "middle")
                    + t(bx + bw / 2, 649, b, 12, 400, "#b6dccd", "middle"))
        if i:
            ax = bx - gap
            band.append(f'<path d="M{ax + 6} 634 h{gap - 12} m-6 -6 l6 6 l-6 6" fill="none" stroke="#b6dccd" '
                        'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')
    band.append(t(600, 690, "One FastAPI app · SQLite · write-once files · not connected to FPL or the city · "
                  "demo data is synthetic", 12.5, 400, "#b6dccd", "middle"))
    g.append(group("band", "".join(band), anim))

    style = ""
    if anim == "video":
        style = ("<style>.v{opacity:0;transform:translateY(12px);transition:opacity .7s ease-out,"
                 "transform .7s ease-out}.v.on{opacity:1;transform:none}</style>")
    elif anim:
        rules_css = []
        for gid, start in STEPS:
            a = start / LOOP * 100
            b = (start + 0.7) / LOOP * 100
            rules_css.append(f"@keyframes k{gid}{{0%,{a:.2f}%{{opacity:0;transform:translateY(10px)}}"
                             f"{b:.2f}%,94%{{opacity:1;transform:none}}100%{{opacity:0}}}}"
                             f".{gid}{{animation:k{gid} {LOOP}s ease-out infinite}}")
        style = ("<style>.a{opacity:0}" + "".join(rules_css)
                 + "@media (prefers-reduced-motion: reduce){.a{animation:none;opacity:1}}</style>")
    title = "SolarPath at a glance: the problem, what SolarPath does, who decides, and how it is built"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'font-family="{FONT}" role="img" aria-label="{title}"><title>{title}</title>{style}'
            f'<rect width="{W}" height="{H}" fill="#fbfaf6"/>' + "".join(g) + "</svg>")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "solarpath_at_a_glance.svg").write_text(build(anim=False))
    (OUT / "solarpath_explainer.svg").write_text(build(anim=True))
    print("Wrote docs/figures/solarpath_at_a_glance.svg and solarpath_explainer.svg")


if __name__ == "__main__":
    main()
