"""Figuras da síndrome gripal nas unidades sentinela (D140): gráfico semanal do estado, calendário unidade × semana e mapa
por trimestre epidemiológico. Entram só quando a rodada recebe a exportação da sentinela.

As unidades aparecem pelo rótulo da tabela (município e, quando há mais de uma no município, letra), nunca por nome ou
código. No mapa, o ponto de cada unidade é o centro do polígono do município (não a sede nem a coordenada da unidade), e
a rosca fica afastada dele, ligada por uma linha; as posições das roscas são as mesmas nos quatro mapas.

Como nas outras figuras, cada marca leva data-k (série), data-w (semana ou unidade) e data-v (valor), para que o desenho
possa ser conferido contra a tabela.
"""
import math
import re
from html import escape

from .figuras import VIRUS, legend, svg, weekly
from .malha import group_paths, paths

RING = VIRUS + [("outro", "Outro vírus", "#9a9a9a")]
NENHUM = "#d5d8dc"
SEM_RESULTADO = '<pattern id="sr" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" fill="#fff"/><rect width="1.4" height="5" fill="#9aa0a6"/></pattern>'
TRIMESTRES = [(1, 13), (14, 26), (27, 39), (40, 53)]


def periodos(se: int) -> list[tuple[str, set[int]]]:
    """Trimestres epidemiológicos até a semana do informe; o último vai até ela."""
    return [(f"SE {a} a {min(b, se)}", set(range(a, min(b, se) + 1))) for a, b in TRIMESTRES if a <= se]


def _defs(s: str) -> str:
    return s.replace("</defs>", SEM_RESULTADO + "</defs>", 1)


def semanas(sem: dict[int, dict], h: int, w: int = 1000) -> str:
    """sem: {AAAASS: linha da tabela por semana}. Fichas por resultado (com vírus, sem vírus, sem resultado de RT-PCR) e a
    positividade (positivas / com resultado), interrompida na semana sem resultado (forma A, escolhida pelo usuário, 22/12)."""
    weeks = sorted(sem)
    pos = ("positividade", "Positividade (% das fichas com resultado)", "#222", {k: (sem[k]["positivas"], sem[k]["analisadas"]) for k in weeks})
    stack = [("positivas", "Com vírus detectado", "#156082", {k: sem[k]["positivas"] for k in weeks}),
             ("negativas", "Sem vírus detectado", NENHUM, {k: sem[k]["analisadas"] - sem[k]["positivas"] for k in weeks}),
             ("sem_resultado", "Sem resultado de RT-PCR", "url(#sr)", {k: sem[k]["fichas"] - sem[k]["analisadas"] for k in weeks})]
    return _defs(weekly(weeks, stack, h, "Fichas de síndrome gripal", [pos], "Positividade"))


def calendario(unidades: list[dict], se: int, h: int, w: int = 1000) -> str:
    """Unidade × semana: célula dividida pelos vírus detectados; cinza = com resultado e nenhum vírus; tracejado = ficha sem
    resultado de RT-PCR; vazio = sem ficha. Acima da célula, o número de fichas com resultado."""
    L, R, T, B = 150, 8, 4, 84
    rh, slot = (h - T - B) / len(unidades), (w - L - R) / se
    s = [f'<rect x="{L + (se - 4) * slot:.1f}" y="{T}" width="{4 * slot:.1f}" height="{h - T - B:.1f}" fill="#f3f1ea"/>']
    for i, u in enumerate(unidades):
        y0 = T + i * rh
        s.append(f'<text x="4" y="{y0 + rh / 2:.1f}" font-size="12.5" font-weight="bold">{escape(u["unidade"])}</text>'
                 f'<text x="4" y="{y0 + rh / 2 + 15:.1f}" font-size="11" fill="#555">{escape(u["sr"])}</text>'
                 f'<line x1="0" x2="{w - R}" y1="{y0 + rh:.1f}" y2="{y0 + rh:.1f}" stroke="#d0d4d8"/>')
        for k, x in u["semanas"].items():
            xx, top, full = L + (int(k) - 1) * slot + .8, y0 + 15, rh - 18
            if not x["analisadas"]:
                s.append(f'<rect class="sr" data-w="{escape(u["unidade"])}" data-s="{k}" data-v="{x["fichas"]}" x="{xx:.2f}" y="{top:.2f}" width="{slot - 1.6:.2f}" height="{full:.2f}" '
                         f'fill="url(#sr)" stroke="#777" stroke-width=".8" stroke-dasharray="2 2"/>')
                continue
            s.append(f'<text class="t" data-w="{escape(u["unidade"])}" data-s="{k}" data-v="{x["analisadas"]}" x="{xx + slot / 2 - .8:.1f}" y="{y0 + 12:.1f}" text-anchor="middle" font-size="9">{x["analisadas"]}</text>')
            tot = sum(x[v] for v, *_ in RING)
            if not tot:
                s.append(f'<rect x="{xx:.2f}" y="{top:.2f}" width="{slot - 1.6:.2f}" height="{full:.2f}" fill="{NENHUM}"/>')
            for v, _, c in RING:
                if x[v]:
                    hh = full * x[v] / tot
                    s.append(f'<rect class="m" data-w="{escape(u["unidade"])}" data-s="{k}" data-k="{v}" data-v="{x[v]}" x="{xx:.2f}" y="{top:.3f}" width="{slot - 1.6:.2f}" height="{hh:.3f}" fill="{c}"/>')
                    top += hh
    for k in range(1, se + 1):
        if se <= 30 or k % 2 == 1 or k == se:
            s.append(f'<text x="{L + (k - .5) * slot:.1f}" y="{h - B + 13}" text-anchor="middle" font-size="10">{k}</text>')
    s.append(f'<text x="{L + (w - L - R) / 2:.0f}" y="{h - B + 29}" text-anchor="middle" font-size="12">Semana epidemiológica dos primeiros sintomas</text>')
    used = [(k, n, c) for k, n, c in RING if any(x[k] for u in unidades for x in u["semanas"].values())]
    lg, _ = legend([("bar", n, c) for _, n, c in used] + [("bar", "Nenhum vírus", NENHUM), ("bar", "Ficha sem resultado de RT-PCR", "url(#sr)")], w, 0, 11.5)
    s.append(f'<g transform="translate(0 {h - 46})">{lg}</g>')
    return svg(w, h, "".join(s), 'data-cal="1"').replace("</defs>", SEM_RESULTADO + "</defs>", 1)


def _dentro(x: float, y: float, p: list[tuple[float, float]]) -> bool:
    out = False
    for (x1, y1), (x2, y2) in zip(p, p[1:] + p[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            out = not out
    return out


def _centro(d: str) -> tuple[float, float]:
    """Ponto do município: centroide de área do maior anel; se ele cair fora (município côncavo, como Sobral), o meio do maior
    trecho interno da linha horizontal que passa pelo centroide."""
    best = None
    for ring in re.findall(r"M([^Z]+)Z", d):
        p = [tuple(map(float, q.split(","))) for q in ring.split("L")]
        a = cx = cy = 0.0
        for (x1, y1), (x2, y2) in zip(p, p[1:] + p[:1]):
            c = x1 * y2 - x2 * y1
            a, cx, cy = a + c, cx + (x1 + x2) * c, cy + (y1 + y2) * c
        if a and (best is None or abs(a) > abs(best[0])):
            best = (a, cx / (3 * a), cy / (3 * a), p)
    _, x, y, p = best
    if _dentro(x, y, p):
        return x, y
    xs = sorted(x1 + (y - y1) * (x2 - x1) / (y2 - y1) for (x1, y1), (x2, y2) in zip(p, p[1:] + p[:1]) if (y1 > y) != (y2 > y))
    a, b = max(zip(xs[0::2], xs[1::2]), key=lambda t: t[1] - t[0])
    return (a + b) / 2, y


def _deteccoes(u: dict, ws: set[int]) -> tuple[int, dict[str, int]]:
    wk = [x for k, x in u["semanas"].items() if int(k) in ws]
    return sum(x["analisadas"] for x in wk), {k: sum(x[k] for x in wk) for k, *_ in RING}


def _posicoes(anc: list[tuple[float, float]], mun: list[str], rad: list[float], centro: tuple[float, float], box: tuple[float, float, float, float]):
    """Roscas em leque a partir do ponto do município, para fora do estado, e afastadas umas das outras até não se tocarem."""
    pos = [None] * len(anc)
    grupos: dict[str, list[int]] = {}
    for i, m in enumerate(mun):
        grupos.setdefault(m, []).append(i)
    for m, idx in grupos.items():
        ax, ay = anc[idx[0]]
        base = math.atan2(ay - centro[1], ax - centro[0])
        n = len(idx)
        for j, i in enumerate(idx):
            ang = base + (j - (n - 1) / 2) * 0.75
            d = 26 + rad[i]
            pos[i] = [ax + d * math.cos(ang), ay + d * math.sin(ang)]
    x0, y0, x1, y1 = box
    for _ in range(400):
        moved = False
        for i in range(len(pos)):
            for j in range(i + 1, len(pos)):
                dx, dy = pos[j][0] - pos[i][0], pos[j][1] - pos[i][1]
                dist, need = math.hypot(dx, dy) or 1e-6, rad[i] + rad[j] + 5
                if dist < need:
                    push = (need - dist) / 2 + .01
                    ux, uy = (dx / dist, dy / dist) if dist > 1e-6 else (1.0, 0.0)
                    pos[i][0] -= ux * push; pos[i][1] -= uy * push
                    pos[j][0] += ux * push; pos[j][1] += uy * push
                    moved = True
        for i, p in enumerate(pos):
            p[0] = min(max(p[0], x0 + rad[i] + 2), x1 - rad[i] - 2)
            p[1] = min(max(p[1], y0 + rad[i] + 2), y1 - rad[i] - 2)
        if not moved:
            break
    return [tuple(p) for p in pos]


def mapa(unidades: list[dict], cod_de: dict[str, str], sr_of: dict[str, str], se: int, h: int, w: int = 1000, r_max: float = 34.0) -> str:
    """Um mapa por trimestre epidemiológico; uma rosca por unidade: cores = vírus detectados, área = número de detecções
    (mesma escala nos quatro mapas), número = unidade (lista embaixo). cod_de: município -> código IBGE de 6 dígitos."""
    per = periodos(se)
    p, vb = paths()
    vx, vy, vw, vh = map(float, vb.split())
    g, _ = group_paths(sr_of)
    cols = 2
    nleg = -(-len(unidades) // 4)
    lgh = 64 + 16 * nleg
    nr = -(-len(per) // cols)
    cw, ch = w / cols, (h - lgh) / nr
    sc = min((ch - 44) / vh, (cw - 120) / vw)
    shade = dict(zip(sorted(set(sr_of.values())), ["#eef3ee", "#f6f1e7", "#eaf0f5", "#f4ecee", "#eeecf4"]))
    maior = max((sum(_deteccoes(u, ws)[1].values()) for u in unidades for _, ws in per), default=0)
    k = min(2.9, r_max / math.sqrt(maior)) if maior else 2.9
    raio = lambda tot: max(8.5, k * math.sqrt(tot)) if tot else 8.5
    # posições comuns aos quatro mapas, no sistema de um quadro (origem no canto do mapa)
    anc = [(c[0] * sc, c[1] * sc) for c in (_centro(p[cod_de[u["mun"]]]) for u in unidades)]
    rad = [max(raio(sum(_deteccoes(u, ws)[1].values())) for _, ws in per) for u in unidades]
    ox_map = 60
    pos = _posicoes(anc, [u["mun"] for u in unidades], rad, (vw * sc / 2, vh * sc / 2), (-ox_map + 4, -20, cw - ox_map - 4, ch - 40))
    s = []
    for i, (label, ws) in enumerate(per):
        ox, oy = (i % cols) * cw, (i // cols) * ch
        tx, ty = ox + ox_map, oy + 32
        s.append(f'<g class="p" data-k="{i}"><text x="{ox + 8:.0f}" y="{oy + 16:.0f}" font-size="14" font-weight="bold">{escape(label)}</text>')
        s.append(f'<g transform="translate({tx:.1f} {ty:.1f}) scale({sc:.5f})">' + "".join(f'<path d="{d}" fill="{shade[sr_of[c]]}" stroke="{shade[sr_of[c]]}" stroke-width="1"/>' for c, d in p.items())
                 + "".join(f'<path d="{d}" fill="none" stroke="#8a8f96" stroke-width="{1.3 / sc:.2f}"/>' for d in g.values()) + "</g>")
        for n, u in enumerate(unidades):
            (X, Y), (cx, cy) = (tx + anc[n][0], ty + anc[n][1]), (tx + pos[n][0], ty + pos[n][1])
            tested, det = _deteccoes(u, ws)
            tot = sum(det.values())
            r = raio(tot)
            s.append(f'<line class="lig" data-w="{escape(u["unidade"])}" x1="{X:.2f}" y1="{Y:.2f}" x2="{cx:.2f}" y2="{cy:.2f}" stroke="#555" stroke-width=".8"/><circle cx="{X:.2f}" cy="{Y:.2f}" r="2.4" fill="#222"/>')
            s.append(f'<g class="u" data-w="{escape(u["unidade"])}" data-n="{tot}" data-t="{tested}" data-cx="{cx:.2f}" data-cy="{cy:.2f}" data-r="{r:.3f}">')
            if tot:
                a0 = -math.pi / 2
                for key, _, c in RING:
                    if det[key]:
                        a1 = a0 + 2 * math.pi * det[key] / tot
                        if det[key] == tot:
                            s.append(f'<circle class="m" data-k="{key}" data-v="{det[key]}" cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.2f}" fill="{c}"/>')
                        else:
                            s.append(f'<path class="m" data-k="{key}" data-v="{det[key]}" d="M{cx:.2f},{cy:.2f}L{cx + r * math.cos(a0):.3f},{cy + r * math.sin(a0):.3f}A{r:.3f},{r:.3f} 0 {int(a1 - a0 > math.pi)} 1 {cx + r * math.cos(a1):.3f},{cy + r * math.sin(a1):.3f}Z" fill="{c}" stroke="#fff" stroke-width=".7"/>')
                        a0 = a1
                s.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(7, r * .45):.1f}" fill="#fff"/>')
            else:
                s.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{NENHUM if tested else "#fff"}" stroke="#777" stroke-width="1"{"" if tested else " stroke-dasharray=\"2 2\""}/>')
            s.append(f'<text x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle" font-size="11" font-weight="bold">{n + 1}</text></g>')
        s.append("</g>")
    used = [(key, nm, c) for key, nm, c in RING if any(x[key] for u in unidades for x in u["semanas"].values())]
    lg, _ = legend([("bar", nm, c) for _, nm, c in used], w, 0, 12)
    yl = h - lgh + 4
    s.append(f'<g transform="translate(0 {yl})">{lg}</g>')
    for n, u in enumerate(unidades):
        s.append(f'<text x="{40 + (n % 4) * 235}" y="{yl + 44 + (n // 4) * 16}" font-size="12"><tspan font-weight="bold">{n + 1}</tspan> {escape(u["unidade"])}</text>')
    s.append(f'<g transform="translate(150 {h - 10})" font-size="12"><circle cx="0" cy="-4" r="6" fill="{NENHUM}" stroke="#777"/><text x="12" y="0">Com resultado e nenhum vírus</text>'
             f'<circle cx="230" cy="-4" r="6" fill="#fff" stroke="#777" stroke-dasharray="2 2"/><text x="242" y="0">Sem ficha com resultado</text><text x="440" y="0">Tamanho: número de vírus detectados</text></g>')
    return svg(w, h, "".join(s), f'data-mapa="sentinela" data-k="{k:.6f}"')
