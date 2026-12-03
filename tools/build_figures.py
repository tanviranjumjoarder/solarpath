"""Draw the one-picture summary of SolarPath, as a still (report) and an animated SVG (README).

    python tools/build_figures.py          # writes docs/figures/solarpath_at_a_glance.svg and solarpath_explainer.svg

Top row: the problem, then what SolarPath checks. Middle: what happens next, with both outcomes (Blocked, with a
fix list; Ready, with a sealed report). Bottom: the architecture. Every claim matches the code and the report: five
document types, RP-1.0 with 14 rules, the P12 arithmetic example, AI off by default, task owners who are project
members, a hashed report, nothing sent to FPL or to the homeowner.
"""
from __future__ import annotations

from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures"
W, H = 1200, 930
INK, MUTED, DEEP, BRAND = "#18211f", "#56635f", "#0c3a30", "#0f5c4a"
RED, RED_SOFT, RED_LINE = "#b8372b", "#fdf1ef", "#efc8c1"
GREEN_SOFT, GREEN_LINE = "#eef6f2", "#cde2d8"
AMBER, AMBER_SOFT, AMBER_LINE = "#b45a07", "#fff6ea", "#f0d6b0"
FONT = "Helvetica Neue, Helvetica, Arial, sans-serif"

# Reveal order for the animated version: (group id, second it appears)
STEPS = [("head", 0.0), ("p1", 0.6), ("p1docs", 1.2), ("p1bad", 2.4), ("p1text", 3.2), ("a1", 4.8), ("p2", 5.0),
         ("p2a", 5.6), ("p2b", 6.8), ("p2flags", 7.6), ("p2c", 9.0), ("a2", 10.6), ("p3", 10.8), ("p3tag", 11.0),
         ("p3bad", 11.6), ("p3good", 14.0), ("p3note", 16.2), ("band", 17.6)]
LOOP = 27.0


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


def arrow_down(x, y):
    return (f'<circle cx="{x}" cy="{y}" r="17" fill="#fff" stroke="{GREEN_LINE}" stroke-width="2"/>'
            f'<path d="M{x - 7} {y - 4} l7 8 l7 -8" fill="none" stroke="{BRAND}" stroke-width="3" '
            'stroke-linecap="round" stroke-linejoin="round"/>')


def bullets(x, y, lines, color=MUTED, size=15, step=23, dot=INK):
    out = []
    for i, s in enumerate(lines):
        out.append(f'<circle cx="{x + 4}" cy="{y + i * step - 5}" r="3.2" fill="{dot}"/>'
                   + t(x + 16, y + i * step, s, size, 400, color))
    return "".join(out)


def build(anim: bool | str) -> str:
    g = []
    g.append(group("head", t(40, 50, "SolarPath", 32, 800, DEEP)
                   + t(212, 50, "checks a solar installer’s papers before they go to FPL", 19, 400, MUTED), anim))

    # 1 the problem (top left)
    g.append(group("p1", f'<rect x="30" y="76" width="520" height="340" rx="18" fill="{RED_SOFT}" '
                   f'stroke="{RED_LINE}" stroke-width="1.5"/>' + badge(60, 108, "1", RED)
                   + t(85, 114, "The problem", 21, 700, INK), anim))
    xs = [52, 152, 252, 352, 452]
    docs = [page(xs[0], 136, w=78, h=98, label="Application"), page(xs[1], 136, w=78, h=98, label="Equipment", lines=2),
            page(xs[2], 136, w=78, h=98, label="System sheet"), page(xs[3], 136, w=78, h=98, label="Handoff"),
            page(xs[4], 136, w=78, h=98, stroke=RED, fill="#fff8f6", dashed=True, label="Permit", lines=0)]
    g.append(group("p1docs", "".join(docs), anim))
    bad = [t(xs[1] + 39, 190, "22 × 400 W", 12.5, 700, RED, "middle"), t(xs[2] + 39, 190, "8.00 kW", 12.5, 700, RED,
                                                                           "middle"),
           f'<circle cx="{xs[2] - 11}" cy="214" r="13" fill="{RED}"/>'
           + t(xs[2] - 11, 220, "≠", 18, 700, "#fff", "middle"),
           t(xs[4] + 39, 196, "?", 38, 700, RED, "middle"), t(xs[4] + 39, 216, "missing", 12, 700, RED, "middle")]
    g.append(group("p1bad", "".join(bad), anim))
    g.append(group("p1text", t(52, 310, "Five papers must agree.", 18, 700, INK)
                   + t(52, 336, "If one is missing, or two disagree, FPL can send the", 15, 400, MUTED)
                   + t(52, 358, "application back, and the job goes round again.", 15, 400, MUTED)
                   + t(52, 388, "Today a coordinator checks every page by hand.", 15, 600, RED), anim))
    g.append(group("a1", arrow(550, 590, 246), anim))

    # 2 what SolarPath does (top right)
    g.append(group("p2", f'<rect x="590" y="76" width="580" height="340" rx="18" fill="{GREEN_SOFT}" '
                   f'stroke="{GREEN_LINE}" stroke-width="1.5"/>' + badge(620, 108, "2", BRAND)
                   + t(645, 114, "What SolarPath checks", 21, 700, INK), anim))
    read = [page(612, 136, w=50, h=62, lines=2), '<rect x="619" y="166" width="30" height="7" rx="3" fill="#f6d77a"/>',
            f'<circle cx="657" cy="184" r="13" fill="none" stroke="{BRAND}" stroke-width="3.5"/>',
            f'<path d="M666 194 l10 10" stroke="{BRAND}" stroke-width="4.5" stroke-linecap="round"/>',
            t(700, 158, "Reads every value", 17, 700, INK),
            t(700, 180, "and keeps the page it came from", 14.5, 400, MUTED)]
    g.append(group("p2a", "".join(read), anim))
    rules = [f'<rect x="614" y="228" width="50" height="62" rx="8" fill="#fff" stroke="{BRAND}" stroke-width="2.5"/>',
             f'<rect x="628" y="222" width="22" height="11" rx="4" fill="{BRAND}"/>']
    for i in range(3):
        rules.append(f'<path d="M622 {248 + i * 14} l5 5 l8 -8" fill="none" stroke="{BRAND}" stroke-width="2.8" '
                     'stroke-linecap="round" stroke-linejoin="round"/>'
                     f'<rect x="640" y="{247 + i * 14}" width="17" height="5" rx="2.5" fill="#cfdcd6"/>')
    rules.append(t(700, 236, "Checks 14 written rules (RP-1.0)", 17, 700, INK))
    g.append(group("p2b", "".join(rules), anim))
    g.append(group("p2flags", chip(700, 248, "Permit missing", RED, "#fff")
                   + chip(838, 248, "22 × 400 W = 8.8 kW, not 8.00", RED, "#fff")
                   + chip(700, 278, "Two different addresses: both kept", AMBER, "#fff"), anim))
    ai = ['<rect x="614" y="324" width="50" height="50" rx="13" fill="#fff" stroke="#6d4bd1" stroke-width="2.5"/>',
          t(639, 356, "AI", 18, 800, "#6d4bd1", "middle"),
          t(700, 334, "AI can help read unfamiliar layouts", 17, 700, INK),
          t(700, 356, "Off by default, so customer papers stay private.", 14.5, 400, MUTED),
          t(700, 377, "Anything it reads must be printed on the page it cites.", 14.5, 400, MUTED)]
    g.append(group("p2c", "".join(ai), anim))
    g.append(group("a2", arrow_down(600, 432), anim))

    # 3 what happens next (full width)
    g.append(group("p3", f'<rect x="30" y="450" width="1140" height="300" rx="18" fill="#fbf6ee" '
                   f'stroke="{AMBER_LINE}" stroke-width="1.5"/>' + badge(60, 482, "3", AMBER)
                   + t(85, 488, "What happens next", 21, 700, INK), anim))
    g.append(group("p3tag", t(1150, 488, "a person always makes the call", 14.5, 600, AMBER, "end"), anim))
    no = [f'<rect x="50" y="506" width="545" height="196" rx="14" fill="#fff" stroke="{RED}" stroke-width="2"/>',
          f'<circle cx="80" cy="534" r="15" fill="{RED}"/>',
          '<path d="M74 528 l12 12 M86 528 l-12 12" stroke="#fff" stroke-width="3.4" stroke-linecap="round"/>',
          t(104, 541, "Something is wrong: Blocked", 18, 700, RED),
          bullets(70, 570, ["A fix list: each problem in plain words, with its page",
                            "Each item gets an owner and a due date",
                            "Coordinator asks the crew, the city or the homeowner",
                            "The new paper arrives and is checked again"], dot=RED),
          '<rect x="66" y="654" width="513" height="40" rx="8" fill="#fdf1ef"/>',
          t(78, 670, "What the coordinator sees:", 11.5, 700, RED),
          t(78, 687, "“R-02: no current PMT document. Next action: obtain it from the installer.”", 12, 400, INK)]
    g.append(group("p3bad", "".join(no), anim))
    yes = ['<rect x="605" y="506" width="545" height="196" rx="14" fill="#fff" stroke="#1d7a4c" stroke-width="2"/>',
           '<circle cx="635" cy="534" r="15" fill="#1d7a4c"/>',
           '<path d="M627 534 l6 6 l11 -12" fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round" '
           'stroke-linejoin="round"/>',
           t(659, 541, "Everything agrees: Ready", 18, 700, "#1d7a4c"),
           bullets(625, 570, ["A reviewer checks each value and accepts",
                              "Sealed report: every value, its page, every rule",
                              "The coordinator submits it to FPL",
                              "A later change sends it back to review"], dot="#1d7a4c"),
           '<rect x="621" y="654" width="513" height="40" rx="8" fill="#eef6f2"/>',
           t(633, 670, "What the sealed report says:", 11.5, 700, "#1d7a4c"),
           t(633, 687, "“Accepted by reviewer1 · Rule pack RP-1.0 · Open items: None · FPL approval: Unknown”",
             12, 400, INK)]
    g.append(group("p3good", "".join(yes), anim))
    g.append(group("p3note", t(600, 730, "The homeowner never logs in. Requests reach them through the installer’s "
                                         "coordinator, and SolarPath never submits anything itself.", 14, 600, MUTED,
                               "middle"), anim))

    # architecture band
    band = [f'<rect x="30" y="768" width="1140" height="142" rx="18" fill="{DEEP}"/>',
            t(56, 797, "How it is built", 16, 700, "#ffffff")]
    boxes = [("Upload", "PDF checked, hashed"), ("Reader", "rules, or AI if on"),
             ("Source check", "value is on its page"), ("Rules RP-1.0", "14 sourced checks"),
             ("Review + guard", "a person accepts"), ("Sealed report", "hashed PDF, kept")]
    bw, gap = 160, 25
    x = (W - 6 * bw - 5 * gap) / 2
    for i, (a, b) in enumerate(boxes):
        bx = x + i * (bw + gap)
        band.append(f'<rect x="{bx}" y="810" width="{bw}" height="56" rx="10" fill="#14493d" stroke="#3f7d69" '
                    'stroke-width="1.5"/>' + t(bx + bw / 2, 833, a, 15, 700, "#ffffff", "middle")
                    + t(bx + bw / 2, 853, b, 12, 400, "#b6dccd", "middle"))
        if i:
            ax = bx - gap
            band.append(f'<path d="M{ax + 6} 838 h{gap - 12} m-6 -6 l6 6 l-6 6" fill="none" stroke="#b6dccd" '
                        'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')
    band.append(t(600, 893, "One FastAPI app · SQLite · write-once files · not connected to FPL or the city · "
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
                             f"{b:.2f}%,95%{{opacity:1;transform:none}}100%{{opacity:0}}}}"
                             f".{gid}{{animation:k{gid} {LOOP}s ease-out infinite}}")
        style = ("<style>.a{opacity:0}" + "".join(rules_css)
                 + "@media (prefers-reduced-motion: reduce){.a{animation:none;opacity:1}}</style>")
    title = ("SolarPath at a glance: the problem, what SolarPath checks, what happens when papers are wrong or right, "
             "and how it is built")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'font-family="{FONT}" role="img" aria-label="{title}"><title>{title}</title>{style}'
            f'<rect width="{W}" height="{H}" fill="#fbfaf6"/>' + "".join(g) + "</svg>")


def build_story() -> str:
    """The story for the README: what goes wrong today, then SolarPath step by step (eli5: big pictures, few words)."""
    sw, sh = 1360, 1012
    out = [f'<defs><marker id="sa" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
           f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{INK}"/></marker></defs>',
           f'<rect width="{sw}" height="{sh}" fill="#fbfaf6"/>',
           t(40, 52, "From a homeowner’s request to a complete FPL package", 28, 800, DEEP)]

    def card(cx, cy, icon, title, sub, ring):
        heads = title.split("\n")  # a long step title may wrap onto two lines
        out.append(f'<circle cx="{cx}" cy="{cy}" r="46" fill="#fff" stroke="{ring}" stroke-width="3"/>' + icon
                   + "".join(t(cx, cy + 82 + k * 22, h, 18, 700, INK, "middle") for k, h in enumerate(heads))
                   + "".join(t(cx, cy + 106 + (len(heads) - 1) * 22 + i * 20, line, 15, 400, MUTED, "middle")
                             for i, line in enumerate(sub)))

    def arrow(x1, x2, y, color=INK):
        out.append(f'<path d="M{x1} {y} H{x2}" stroke="{color}" stroke-width="2.5" marker-end="url(#sa)"/>')

    def house(cx, cy):
        return (f'<path d="M{cx - 24} {cy + 2} L{cx} {cy - 22} L{cx + 24} {cy + 2}" fill="none" stroke="{INK}" '
                f'stroke-width="3" stroke-linejoin="round"/><rect x="{cx - 17}" y="{cy}" width="34" height="22" '
                f'fill="none" stroke="{INK}" stroke-width="3"/><rect x="{cx - 14}" y="{cy - 12}" width="16" height="7" '
                f'transform="rotate(-42 {cx - 6} {cy - 9})" fill="#2f6fb0"/>'
                f'<circle cx="{cx + 20}" cy="{cy - 22}" r="7" fill="#f2b705"/>')

    def docs(cx, cy, color=INK):
        return "".join(f'<rect x="{cx - 16 + k * 7}" y="{cy - 22 + k * 5}" width="28" height="36" rx="3" fill="#fff" '
                       f'stroke="{color}" stroke-width="2.5"/>' for k in range(3))

    def warn(cx, cy):
        return (f'<path d="M{cx} {cy - 26} L{cx + 28} {cy + 22} H{cx - 28} z" fill="{RED}"/>'
                + t(cx, cy + 15, "!", 30, 800, "#fff", "middle"))

    def back(cx, cy):
        return (f'<path d="M{cx + 20} {cy + 14} A22 22 0 1 0 {cx - 22} {cy + 2}" fill="none" stroke="{RED}" '
                f'stroke-width="4"/><path d="M{cx - 32} {cy - 4} l10 12 l10 -12" fill="none" stroke="{RED}" '
                f'stroke-width="4" stroke-linejoin="round"/>')

    def clock(cx, cy):
        return (f'<circle cx="{cx}" cy="{cy}" r="24" fill="none" stroke="{AMBER}" stroke-width="4"/>'
                f'<path d="M{cx} {cy - 14} V{cy} H{cx + 12}" fill="none" stroke="{AMBER}" stroke-width="4" '
                'stroke-linecap="round"/>')

    def upload(cx, cy):
        return (docs(cx - 4, cy + 4, BRAND) + f'<path d="M{cx + 22} {cy + 8} V{cy - 22} m-10 10 l10 -10 l10 10" '
                f'fill="none" stroke="{BRAND}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')

    def magnify(cx, cy):
        return (f'<rect x="{cx - 24}" y="{cy - 24}" width="34" height="42" rx="3" fill="#fff" stroke="{BRAND}" '
                f'stroke-width="2.5"/><rect x="{cx - 19}" y="{cy - 6}" width="24" height="6" fill="#f6d77a"/>'
                f'<circle cx="{cx + 10}" cy="{cy + 6}" r="12" fill="none" stroke="{BRAND}" stroke-width="4"/>'
                f'<path d="M{cx + 19} {cy + 15} l10 10" stroke="{BRAND}" stroke-width="5" stroke-linecap="round"/>')

    def rules(cx, cy):
        r = [f'<rect x="{cx - 20}" y="{cy - 24}" width="40" height="50" rx="5" fill="#fff" stroke="{BRAND}" '
             'stroke-width="2.5"/>']
        for k in range(3):
            r.append(f'<path d="M{cx - 13} {cy - 9 + k * 13} l4 4 l7 -7" fill="none" stroke="{BRAND}" '
                     f'stroke-width="2.6" stroke-linecap="round"/><rect x="{cx}" y="{cy - 9 + k * 13}" width="12" '
                     'height="4" rx="2" fill="#cfdcd6"/>')
        return "".join(r)

    def fixlist(cx, cy):
        r = [f'<rect x="{cx - 22}" y="{cy - 24}" width="44" height="50" rx="5" fill="#fff" stroke="{RED}" '
             'stroke-width="2.5"/>']
        for k in range(3):
            r.append(f'<circle cx="{cx - 12}" cy="{cy - 11 + k * 13}" r="3.5" fill="{RED}"/><rect x="{cx - 4}" '
                     f'y="{cy - 13 + k * 13}" width="18" height="4" rx="2" fill="#e8c9c4"/>')
        return "".join(r)

    def stamp(cx, cy):
        return (f'<g transform="rotate(-10 {cx} {cy})"><rect x="{cx - 30}" y="{cy - 13}" width="60" height="26" '
                f'rx="5" fill="#fff" stroke="#1d7a4c" stroke-width="3"/>' + t(cx, cy + 6, "READY", 14, 800,
                                                                               "#1d7a4c", "middle") + "</g>")

    def send(cx, cy):
        return (f'<path d="M{cx - 24} {cy + 2} L{cx + 26} {cy - 20} L{cx + 8} {cy + 24} L{cx} {cy + 6} z" '
                f'fill="#fff" stroke="{BRAND}" stroke-width="3" stroke-linejoin="round"/>'
                f'<path d="M{cx} {cy + 6} L{cx + 26} {cy - 20}" stroke="{BRAND}" stroke-width="2.5"/>')

    # row 1: today
    out.append(f'<rect x="24" y="80" width="{sw - 48}" height="284" rx="20" fill="{RED_SOFT}" stroke="{RED_LINE}"/>'
               + t(48, 116, "Today, without a check", 20, 700, RED))
    xs1 = [150, 415, 680, 945, 1210]
    steps1 = [(house, "Homeowner wants solar", ["relies on the installer", "for the technical papers"]),
              (docs, "Installer’s office coordinator\ngathers papers",
               ["from the designer, the", "city and the homeowner"]),
              (warn, "Something slips through", ["a missing permit,", "a wrong kW sum"]),
              (back, "FPL sends it back", ["fix, resubmit and", "wait for review again"]),
              (clock, "The homeowner waits", ["system cannot run;", "time is lost on both sides"])]
    for x, (icon, title, sub) in zip(xs1, steps1, strict=True):
        card(x, 190, icon(x, 190), title, sub, RED_LINE)
    for a, b in zip(xs1, xs1[1:], strict=False):
        arrow(a + 58, b - 58, 190)

    # row 2: the whole flow with SolarPath, in two lines of four steps (moved down for the two-line titles above)
    out.append('<g transform="translate(0 22)">')
    out.append(f'<rect x="24" y="358" width="{sw - 48}" height="574" rx="20" fill="{GREEN_SOFT}" '
               f'stroke="{GREEN_LINE}"/>' + t(48, 394, "With SolarPath, step by step", 20, 700, BRAND))
    cols = [190, 520, 850, 1180]
    ya, yb = 478, 752  # circle centres of the two lines
    steps2 = [(house, "1. Homeowner\nwants solar", ["asks an installer; signs", "the FPL application"], AMBER_LINE),
              (docs, "2. Installer’s office\ncoordinator gathers papers",
               ["from the designer, the", "city and the homeowner"], AMBER_LINE),
              (upload, "3. Installer’s office coordinator\nuploads them to SolarPath",
               ["each PDF checked,", "hashed and versioned"], GREEN_LINE),
              (magnify, "4. SolarPath reads\nevery value", ["and keeps the page", "it came from"], GREEN_LINE),
              (rules, "5. SolarPath checks\n14 rules", ["missing papers, wrong", "sums, values that disagree"],
               GREEN_LINE),
              (fixlist, "6. Fix list\nif something is wrong", ["owner and due date; the new", "paper is checked again"],
               GREEN_LINE),
              (stamp, "7. Reviewer checks\nand accepts", ["each value against its page;", "sealed report kept"],
               GREEN_LINE),
              (send, "8. Installer’s office\ncoordinator submits to FPL", ["by FPL’s own process;", "FPL decides"],
               AMBER_LINE)]
    # who does each part
    out.append(t((cols[0] + cols[1]) / 2, 420, "BEFORE SOLARPATH · in the installer’s office", 13, 800, AMBER,
                 "middle"))
    for x0, x1, y0, y1, label in [(690, 1298, 412, 640, "INSIDE SOLARPATH"),
                                  (40, 1012, 688, 916, "INSIDE SOLARPATH · the installer’s coordinator and reviewer")]:
        mid = (x0 + x1) / 2
        out.append(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" rx="16" fill="none" '
                   f'stroke="{BRAND}" stroke-width="2" stroke-dasharray="8 6"/>'
                   f'<rect x="{mid - len(label) * 4.1}" y="{y0 - 11}" width="{len(label) * 8.2}" height="22" rx="11" '
                   f'fill="{GREEN_SOFT}"/>' + t(mid, y0 + 5, label, 13, 800, BRAND, "middle"))
    out.append(t(cols[3], 694, "OUTSIDE THE APP", 13, 800, AMBER, "middle"))
    for k, (icon, title, sub, ring) in enumerate(steps2):
        x, y = cols[k % 4], (ya if k < 4 else yb)
        card(x, y, icon(x, y), title, sub, ring)
    for y in (ya, yb):
        for a, b in zip(cols, cols[1:], strict=False):
            arrow(a + 58, b - 58, y)
    # step 4 continues to step 5 on the next line
    out.append(f'<path d="M{cols[3] + 50} {ya} H1324 V662 H{cols[0]} V{yb - 52}" fill="none" stroke="{INK}" '
               'stroke-width="2.5" stroke-linejoin="round" marker-end="url(#sa)"/>')
    out.append(t((cols[0] + cols[1]) / 2, yb - 12, "if wrong", 13, 700, RED, "middle"))
    out.append(t((cols[1] + cols[2]) / 2, yb - 12, "all clear", 13, 700, "#1d7a4c", "middle"))
    out.append(t(sw / 2, 966, "Built for the installer’s office; the homeowner, crew and city do not log in. Problems "
                              "can be found and fixed before FPL sees the package.",
                 15, 600, MUTED, "middle"))
    out.append("</g>")
    title = "SolarPath story: what goes wrong today, and how SolarPath checks the package step by step"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sw} {sh}" width="{sw}" height="{sh}" '
            f'font-family="{FONT}" role="img" aria-label="{title}"><title>{title}</title>' + "".join(out) + "</svg>")


def build_state() -> str:
    """UML state machine for project readiness (SM-01), drawn cleanly for the Word report."""
    sw, sh = 900, 660
    out = ['<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
           'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#33413c"/></marker></defs>',
           f'<rect width="{sw}" height="{sh}" fill="#ffffff"/>']

    def state(x, y, w, label, fill, stroke):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="46" rx="16" fill="{fill}" stroke="{stroke}" '
                   'stroke-width="2"/>' + t(x + w / 2, y + 30, label, 20, 700, INK, "middle"))

    def line(d, label="", lx=0, ly=0, anchor="start", dashed=False):
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        out.append(f'<path d="{d}" fill="none" stroke="#33413c" stroke-width="1.8"{dash} marker-end="url(#ah)"/>')
        for i, part in enumerate(label.split("\n") if label else []):
            out.append(t(lx, ly + i * 19, part, 16, 400, "#33413c", anchor))

    cx, cw = 320, 200  # centre column
    out.append(f'<circle cx="{cx + cw / 2}" cy="26" r="9" fill="#18211f"/>')
    line(f"M{cx + cw / 2} 35 V62")
    state(cx, 64, cw, "Collecting", "#eef3f1", "#5a6b65")
    state(cx, 164, cw, "Processing", "#eef3f1", "#5a6b65")
    state(cx, 264, cw, "Under review", "#eef3f1", "#5a6b65")
    state(cx, 384, cw, "Eligible", "#e3f1e8", "#1d7a4c")
    state(cx, 504, cw, "Accepted", "#d4ecdd", "#1d7a4c")
    state(20, 264, 150, "Blocked", RED_SOFT, RED)
    state(700, 264, 170, "Out of scope", "#f1f1f1", "#7a7a7a")
    state(700, 504, 170, "Stale", AMBER_SOFT, AMBER)
    m = cx + cw / 2
    line(f"M{m} 110 V162", "context complete", m + 10, 141)
    line(f"M{m} 210 V262", "jobs finished, rules run", m + 10, 238)
    line(f"M{m} 310 V382", "all values reviewed,\nno blocking flag open", m + 10, 336)
    line(f"M{m} 430 V502", "reviewer accepts\n[guard re-checks all]", m + 10, 456)
    line(f"M{cx} 276 H172", "blocking flag open", 245, 260, "middle")
    line(f"M172 300 H{cx - 2}", "evidence closes flag", 245, 330, "middle")
    line(f"M{cx + cw} 278 H698", "R-01 or R-05", 610, 266, "middle")
    line("M785 262 V87 H522", "context corrected", 777, 175, "end")
    line(f"M{cx + cw} 527 H698", "a version\nchanges", 610, 498, "middle")
    line("M785 502 V430 H650 V300 H522", "re-review\ntask opened", 793, 462)
    out.append('<path d="M20 566 h316 l14 14 v68 h-330 z" fill="#fffbea" stroke="#c9b458" stroke-width="1.2"/>'
               + t(34, 593, "Internal readiness only. City permit and", 15, 400, INK)
               + t(34, 614, "FPL approval are separate records that", 15, 400, INK)
               + t(34, 635, "SolarPath never sets.", 15, 400, INK))
    title = "UML state machine for project readiness (SM-01)"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sw} {sh}" width="{sw}" height="{sh}" '
            f'font-family="{FONT}" role="img" aria-label="{title}"><title>{title}</title>' + "".join(out) + "</svg>")


def export_png(svg: Path, png: Path, scale: float = 2.5, size: tuple[int, int] = (W, H)) -> None:
    """A sharp PNG of an SVG, for PowerPoint and Word (which do not read SVG text reliably)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": size[0], "height": size[1]}, device_scale_factor=scale)
        page.goto(svg.resolve().as_uri())
        page.screenshot(path=str(png))
        browser.close()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "solarpath_at_a_glance.svg").write_text(build(anim=False))
    (OUT / "solarpath_explainer.svg").write_text(build(anim=True))
    export_png(OUT / "solarpath_at_a_glance.svg", OUT / "solarpath_at_a_glance.png")
    (OUT / "story_flow.svg").write_text(build_story())
    export_png(OUT / "story_flow.svg", OUT / "story_flow.png", 2, (1360, 1012))
    (OUT / "state_model.svg").write_text(build_state())
    export_png(OUT / "state_model.svg", OUT / "state_model.png", 3, (900, 660))
    print("Wrote docs/figures/: solarpath_at_a_glance (svg, png), solarpath_explainer.svg, story_flow (svg, png), "
          "state_model (svg, png)")


if __name__ == "__main__":
    main()
