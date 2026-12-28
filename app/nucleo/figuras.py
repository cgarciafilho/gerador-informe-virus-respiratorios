"""As seis figuras do informe em SVG, uma função para cada tipo. Todo eixo de valor começa no zero.

Cada marca leva data-k (série), data-w (semana, faixa de idade ou município) e data-v (valor), e a raiz do SVG leva a
geometria do eixo (data-y0 = pixel do zero, data-ytop, data-ymax, data-pmax), para que o desenho possa ser conferido
contra a tabela. Desenhadas com 1000 px de largura (a largura do texto da página do informe).
"""
import re
from html import escape

from . import calculo
from .malha import group_paths, paths

FONT = "Liberation Sans, Arial, sans-serif"
VIRUS = [("rino", "Rinovírus", "#ffc000"), ("flu_a", "Influenza A", "#c00000"), ("flu_b", "Influenza B", "#265b18"), ("vsr", "VSR", "#d455c8"),
         ("adeno", "Adenovírus", "#00a3dc"), ("mpv", "Metapneumovírus", "#e66e14"), ("sars2", "SARS-CoV-2", "#1aa38d")]
CLASSE = [("covid19", "Covid-19", "#1aa38d"), ("influenza", "Influenza", "#c00000"), ("outro_virus", "Outro vírus respiratório", "#7030a0"),
          ("outro_agente", "Outro agente etiológico", "#0070c0"), ("em_investigacao", "Em investigação", "#808080"), ("nao_especificado", "Não especificada", "url(#h)")]
SRAG_VIRUS = [("covid" if k == "sars2" else k, n, c) for k, n, c in VIRUS]
MAP_BREAKS = [1, 3, 7, 13, 40]   # classes fixas, para que os mapas de edições diferentes possam ser comparados
BLUES = ["#d6e6f4", "#abd0e6", "#6aaed6", "#3787c0", "#0b4a8f"]
HATCH = ('<defs><pattern id="h" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="4" height="4" fill="#fff"/>'
         '<rect width="1.6" height="4" fill="#7fa3a3"/></pattern></defs>')


def br(x, d=0):
    return f"{x:,.{d}f}".replace(",", "·").replace(".", ",").replace("·", ".")


def nice(m, steps=5):
    """(top of the axis, step), both round, top >= m."""
    if m <= 0:
        return 1, 1
    for mag in (1, 10, 100, 1000, 10000, 100000):
        for k in (1, 2, 2.5, 5):
            st = k * mag
            if st == int(st) and st * steps >= m:
                n = -(-m // st)
                return int(st * n), int(st)
    raise ValueError(m)


def svg(w, h, body, extra=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}" font-size="13" fill="#222" {extra}>{HATCH}{body}</svg>')


def legend(items, w, y, size=13):
    """Centered legend, in as many rows as needed; returns (svg, height)."""
    rows, cur, x = [], [], 0
    for kind, name, color in items:
        wd = 24 + 7.0 * len(name) + 16
        if cur and x + wd > w - 20:
            rows.append((cur, x))
            cur, x = [], 0
        cur.append((kind, name, color, x))
        x += wd
    rows.append((cur, x))
    s = []
    for i, (row, tot) in enumerate(rows):
        yy, x0 = y + i * 19, (w - tot) / 2
        for kind, name, color, x in row:
            mark = (f'<rect x="{x0 + x:.1f}" y="{yy}" width="16" height="11" fill="{color}" stroke="#999" stroke-width=".4"/>' if kind == "bar"
                    else f'<line x1="{x0 + x:.1f}" x2="{x0 + x + 18:.1f}" y1="{yy + 6}" y2="{yy + 6}" stroke="{color}" stroke-width="3"/>')
            s.append(f'{mark}<text x="{x0 + x + 23:.1f}" y="{yy + 10}" font-size="{size}">{escape(name)}</text>')
    return "".join(s), 19 * len(rows)


def weekly(weeks, stack, h, ytitle, lines=None, ptitle=None, labels=False, w=1000, prelim=4):
    """Stacked bars per week (stack = [(key, name, color, {week: value})]) and optional lines in % on the right axis
    (lines = [(key, name, color, {week: (num, den)})])."""
    L, R, T = 62, (62 if lines else 14), 12
    items = [("bar", n, c) for _, n, c, _ in stack] + [("line", n, c) for _, n, c, _ in lines or []]
    lg, lh = legend(items, w, 0)
    B = 52 + lh
    ph, slot = h - T - B, (w - L - R) / len(weeks)
    tot = {k: sum(v[k] for *_, v in stack) for k in weeks}
    ymax, step = nice(max(tot.values()) * (1.10 if labels else 1.0))
    y = lambda v: T + ph * (1 - v / ymax)
    x = lambda i: L + i * slot
    s = [f'<rect x="{x(len(weeks) - prelim):.1f}" y="{T}" width="{prelim * slot:.1f}" height="{ph}" fill="#f3f1ea"/>']
    for v in range(0, ymax + 1, step):
        s.append(f'<line x1="{L}" x2="{w - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{"#444" if v == 0 else "#e2e4e7"}"/><text x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end" data-tick="{v}">{br(v)}</text>')
    pmax = 0
    if lines:
        pmax, pstep = nice(max((100 * a / b for *_, d in lines for a, b in d.values() if b), default=0))
        for v in range(0, pmax + 1, pstep):
            s.append(f'<text x="{w - R + 6}" y="{T + ph * (1 - v / pmax) + 4:.1f}" data-ptick="{v}">{v}%</text>')
    for i, k in enumerate(weeks):
        base = 0
        for key, _, color, d in stack:
            if d[k]:
                s.append(f'<rect class="m" data-k="{key}" data-w="{k}" data-v="{d[k]}" x="{x(i) + 1.2:.2f}" y="{y(base + d[k]):.3f}" width="{slot - 2.4:.2f}" height="{y(base) - y(base + d[k]):.3f}" fill="{color}"/>')
                base += d[k]
        s.append(f'<text x="{x(i) + slot / 2:.1f}" y="{T + ph + 14}" text-anchor="middle" font-size="11">{k % 100}</text>')
    for key, _, color, d in lines or []:
        trechos, cur = [], []                         # week without samples (only in a region): the line breaks there
        for i, k in enumerate(weeks):
            if d[k][1]:
                cur.append((x(i) + slot / 2, T + ph * (1 - 100 * d[k][0] / d[k][1] / pmax)))
            elif cur:
                trechos.append(cur)
                cur = []
        trechos += [cur] if cur else []
        for pts in trechos:
            s.append(f'<polyline class="l" data-k="{key}" points="{" ".join(f"{a:.2f},{b:.3f}" for a, b in pts)}" fill="none" stroke="{color}" stroke-width="2.4" stroke-linejoin="round"/>')
    if labels:   # over the lines, with a white outline
        s += [f'<text transform="translate({x(i) + slot / 2 + 3.6:.1f} {y(tot[k]) - 3:.1f}) rotate(-90)" font-size="10" fill="#333" stroke="#fff" stroke-width="2.6" paint-order="stroke" stroke-linejoin="round">{br(tot[k])}</text>' for i, k in enumerate(weeks)]
    years = sorted({k // 100 for k in weeks})
    for yr in years:
        idx = [i for i, k in enumerate(weeks) if k // 100 == yr]
        s.append(f'<line x1="{x(idx[0]) + 2:.1f}" x2="{x(idx[-1] + 1) - 2:.1f}" y1="{T + ph + 20}" y2="{T + ph + 20}" stroke="#999"/><text x="{(x(idx[0]) + x(idx[-1] + 1)) / 2:.1f}" y="{T + ph + 34}" text-anchor="middle">{yr}</text>')
    s.append(f'<text transform="translate(14 {T + ph / 2:.0f}) rotate(-90)" text-anchor="middle">{escape(ytitle)}</text>')
    if lines:
        s.append(f'<text transform="translate({w - 5} {T + ph / 2:.0f}) rotate(-90)" text-anchor="middle">{escape(ptitle)}</text>')
    s.append(f'<g transform="translate(0 {T + ph + 45:.0f})">{lg}</g>')
    return svg(w, h, "".join(s), f'data-y0="{T + ph}" data-ytop="{T}" data-ymax="{ymax}" data-pmax="{pmax}" data-x0="{L}" data-slot="{slot}"')


def age_sex(a, h, w=690, folga=False):
    """a = {band: {"F": n, "M": n}}, youngest first; women to the left, men to the right, both from zero.
    folga (regions): when the largest bar would reach the edge, a larger axis top, so the bar does not cover the band label."""
    bands = list(a)[::-1]
    top, B, mid = 6, 46, w / 2 + 35
    rh = (h - top - B) / len(bands)
    m = max(max(v.values()) for v in a.values())
    vmax, step = nice(m, 4)
    if folga and m * 1.1 > vmax:
        vmax, step = nice(m * 1.1, 4)
    half = w - mid - 40
    k = half / vmax
    s = []
    for v in range(0, vmax + 1, step):
        for sg in ((1,) if v == 0 else (-1, 1)):
            xx = mid + sg * v * k
            s.append(f'<line x1="{xx:.1f}" x2="{xx:.1f}" y1="{top}" y2="{h - B}" stroke="{"#444" if v == 0 else "#e2e4e7"}"/><text x="{xx:.1f}" y="{h - B + 15}" text-anchor="middle" data-tick="{v}">{v}</text>')
    for i, b in enumerate(bands):
        yy, f, m = top + i * rh, a[b]["F"], a[b]["M"]
        lab = b if "mes" in b else ("70 anos ou mais" if b == "70+" else b + " anos")
        s.append(f'<text x="112" y="{yy + rh / 2 + 4.5:.1f}" text-anchor="end">{lab}</text>')
        s.append(f'<rect class="m" data-k="F" data-w="{b}" data-v="{f}" x="{mid - f * k:.3f}" y="{yy + 2:.2f}" width="{f * k:.3f}" height="{rh - 4:.2f}" fill="#9cc3e8"/><text x="{mid - f * k - 5:.1f}" y="{yy + rh / 2 + 4.5:.1f}" text-anchor="end">{f}</text>')
        s.append(f'<rect class="m" data-k="M" data-w="{b}" data-v="{m}" x="{mid:.3f}" y="{yy + 2:.2f}" width="{m * k:.3f}" height="{rh - 4:.2f}" fill="#156082"/><text x="{mid + m * k + 5:.1f}" y="{yy + rh / 2 + 4.5:.1f}">{m}</text>')
    lg, _ = legend([("bar", "Feminino", "#9cc3e8"), ("bar", "Masculino", "#156082")], 2 * (w - mid) , 0)
    s.append(f'<g transform="translate({mid - (w - mid):.0f} {h - 17})">{lg}</g>')
    return svg(w, h, "".join(s), f'data-x0="{mid}" data-xmax="{vmax}" data-xpx="{half}"')


def city_map(mun, top10, names, sr_of, h, w=1000, regiao=None):
    """regiao: only that health region's municipalities, framed to fill the space, with the region's outline."""
    p, vb = paths()
    vx, vy, vw, vh = map(float, vb.split())
    g, _ = group_paths(sr_of)
    sc = (h - 8) / vh
    if regiao is not None:
        p = {c: d for c, d in p.items() if sr_of[c] == regiao}
        g = {regiao: g[regiao]}
        xy = [tuple(map(float, q.split(","))) for d in p.values() for q in re.findall(r"-?[\d.]+,-?[\d.]+", d)]
        vx, vy = min(q[0] for q in xy), min(q[1] for q in xy)
        vw, vh = max(q[0] for q in xy) - vx, max(q[1] for q in xy) - vy
        sc = min((h - 8) / vh, (w - 90 - 50 - 270 - 20) / vw)
    cls = lambda v: -1 if not v else sum(v >= b for b in MAP_BREAKS) - 1
    x0 = 90
    s = [f'<g transform="translate({x0} 4) scale({sc:.5f}) translate({-vx} {-vy})">']
    s += [f'<path class="m" data-k="mun" data-w="{c}" data-v="{mun.get(c, 0)}" data-c="{cls(mun.get(c, 0))}" d="{d}" fill="{BLUES[cls(mun[c])] if mun.get(c) else "#fff"}" stroke="#8a8f96" stroke-width="{.7 / sc:.3f}"/>' for c, d in p.items()]
    s += [f'<path d="{d}" fill="none" stroke="#111" stroke-width="{1.7 / sc:.3f}"/>' for d in g.values()]
    s.append("</g>")
    tx = x0 + vw * sc + 50
    s.append(f'<rect x="{tx}" y="8" width="270" height="22" fill="#156082"/><text x="{tx + 8}" y="24" fill="#fff" font-weight="bold">Município</text><text x="{tx + 262}" y="24" fill="#fff" font-weight="bold" text-anchor="end">Casos</text>')
    for i, c in enumerate(top10):
        yy = 46 + i * 19
        s.append(f'<text x="{tx + 8}" y="{yy}">{escape(names[c])}</text><text class="t" data-w="{c}" data-v="{mun[c]}" x="{tx + 262}" y="{yy}" text-anchor="end">{mun[c]}</text><line x1="{tx}" x2="{tx + 270}" y1="{yy + 5}" y2="{yy + 5}" stroke="#e2e4e7"/>')
    ly = 46 + 19 * len(top10) + 16
    rng = ["Sem casos"] + [(f"{a} a {b - 1} casos") for a, b in zip(MAP_BREAKS, MAP_BREAKS[1:])] + [f"{MAP_BREAKS[-1]} casos ou mais"]
    for i, (r, c) in enumerate(zip(rng, ["#fff"] + BLUES)):
        xx, yy = tx + (i % 2) * 140, ly + (i // 2) * 20
        s.append(f'<rect x="{xx}" y="{yy}" width="18" height="12" fill="{c}" stroke="#8a8f96" stroke-width=".7"/><text x="{xx + 24}" y="{yy + 11}">{r}</text>')
    limite = "Limite das regiões de saúde" if regiao is None else "Limite da região de saúde"
    s.append(f'<line x1="{tx}" x2="{tx + 18}" y1="{ly + 68}" y2="{ly + 68}" stroke="#111" stroke-width="1.8"/><text x="{tx + 24}" y="{ly + 72}">{limite}</text>')
    return svg(w, h, "".join(s), 'data-mapa="1"')


def desenhar(S: dict, sizes: dict[int, int], regiao: str | None = None) -> dict[int, str]:
    """{número da figura: SVG}, a partir das séries da rodada (series.json, ou uma região de series_regioes.json com regiao)
    e da altura de cada figura em px."""
    weeks = S["weeks"]
    ints = lambda d: {int(k): v for k, v in d.items()}
    gal, cl, vi = ints(S["gal"]), ints(S["classe"]), ints(S["virus"])
    line = lambda den: [(k, n, c, {w: (gal[w][k], gal[w][den]) for w in weeks}) for k, n, c in VIRUS]
    bars = lambda k, n, c: [(k, n, c, {w: gal[w][k] for w in weeks})]
    reg = calculo.regions()
    return {
        1: weekly(weeks, bars("amostras", "Amostras analisadas", "#d9d4be"), sizes[1], "Amostras", line("amostras"), "Positividade", True),
        2: weekly(weeks, bars("positivas", "Amostras positivas", "#d3d7db"), sizes[2], "Amostras positivas", line("positivas"), "% das positivas", True),
        3: weekly(weeks, [(k, n, c, {w: cl[w][k] for w in weeks}) for k, n, c in CLASSE], sizes[3], "Casos de SRAG", labels=True),
        4: weekly(weeks, [(k, n, c, {w: vi[w][k] for w in weeks}) for k, n, c in SRAG_VIRUS], sizes[4], "Vírus identificados", labels=True),
        5: age_sex(S["idade"], sizes[5], folga=regiao is not None),
        6: city_map(S["mun"], S["top10"], S["nomes"], dict(zip(reg["cod_mun_res"], reg["sr"])), sizes[6], regiao=regiao)}


def barras(itens, xtitle, w=760, ordenar=False):
    """Horizontal bars from zero, one per category: itens = [(key, name, color, n, pct or None)]; label "n (pct%)".
    Used in the workbook's four-week sheets. Each bar carries data-k and data-v, and the root the axis geometry."""
    if ordenar:
        itens = sorted(itens, key=lambda t: -t[3])
    L, R, T, row = 190, 110, 10, 30
    h = T + row * len(itens) + 44
    pw = w - L - R
    xmax, step = nice(max([t[3] for t in itens] + [1]))
    x = lambda v: L + pw * v / xmax
    s = []
    for v in range(0, xmax + 1, step):
        s.append(f'<line x1="{x(v):.1f}" x2="{x(v):.1f}" y1="{T}" y2="{T + row * len(itens)}" stroke="{"#444" if v == 0 else "#e2e4e7"}"/>'
                 f'<text x="{x(v):.1f}" y="{T + row * len(itens) + 16}" text-anchor="middle" font-size="12" data-tick="{v}">{br(v)}</text>')
    for i, (key, name, color, n, pct) in enumerate(itens):
        yy = T + i * row
        s.append(f'<text x="{L - 8}" y="{yy + row / 2 + 5:.1f}" text-anchor="end">{escape(name)}</text>')
        if n:
            s.append(f'<rect class="m" data-k="{key}" data-v="{n}" x="{x(0):.2f}" y="{yy + 5}" width="{x(n) - x(0):.3f}" height="{row - 10}" fill="{color}" stroke="#999" stroke-width=".4"/>')
        lab = br(n) + (f" ({br(pct, 1)}%)" if pct is not None else "")
        s.append(f'<text x="{x(n) + 6:.1f}" y="{yy + row / 2 + 5:.1f}">{lab}</text>')
    s.append(f'<text x="{L + pw / 2:.1f}" y="{h - 6}" text-anchor="middle">{escape(xtitle)}</text>')
    return svg(w, h, "".join(s), f'data-x0="{L}" data-xmax="{xmax}" data-pw="{pw}"')
