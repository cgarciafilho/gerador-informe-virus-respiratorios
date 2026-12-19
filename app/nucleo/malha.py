"""Contornos dos 184 municípios do Ceará em SVG, a partir da malha municipal do IBGE (API de malhas, v3, qualidade
intermediária, em TopoJSON: tabelas/malha_ce_municipios_topo.json). Sem biblioteca externa.

Leitura do TopoJSON (o que o formato tem aqui): os arcos são pontos quantizados, guardados como diferenças; uma geometria
aponta para os arcos por índice, e o índice negativo -k quer dizer o arco (k - 1) ao contrário. Projeção: plate carrée
com a escala corrigida pelo cosseno da latitude do centro, y para baixo, largura de WIDTH unidades, uma casa decimal.

group_paths() junta municípios em grupos (região de saúde) usando a própria topologia: o arco que dois municípios do mesmo
grupo compartilham é usado duas vezes e é divisa interna, então sai; os arcos usados uma vez são o contorno do grupo.
"""
import hashlib
import json
import math
from pathlib import Path

from .calculo import Parou

TOPO = Path(__file__).resolve().parent.parent / "tabelas" / "malha_ce_municipios_topo.json"
SHA256 = "de89bf65c8c5381fcd25ebad2b9b34a7f4881b6ef2e658030edecfd58f9efce2"   # arquivo baixado da API de malhas do IBGE
WIDTH = 600.0


def _arcs(topo: dict) -> list[list[tuple[float, float]]]:
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    out = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        out.append(pts)
    return out


def _ring(arcs: list, idx: list[int]) -> list[tuple[float, float]]:
    pts: list = []
    for i in idx:
        a = arcs[i] if i >= 0 else list(reversed(arcs[~i]))
        pts += a if not pts else a[1:]
    return pts


def paths(cod_len: int = 6) -> tuple[dict[str, str], str]:
    """{municipality code (first cod_len digits): SVG path}, viewBox string."""
    raw = TOPO.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise Parou(f"{TOPO.name}: o arquivo da malha foi alterado (SHA-256 diferente do original)")
    topo = json.loads(raw)
    arcs = _arcs(topo)
    obj = next(iter(topo["objects"].values()))
    rings_by_code: dict[str, list] = {}
    for g in obj["geometries"]:
        polys = g["arcs"] if g["type"] == "Polygon" else [p for p in g["arcs"]]
        if g["type"] == "MultiPolygon":
            polys = [ring for poly in g["arcs"] for ring in poly]
        rings_by_code[str(g["properties"]["codarea"])[:cod_len]] = [_ring(arcs, r) for r in polys]
    lons = [p[0] for rings in rings_by_code.values() for r in rings for p in r]
    lats = [p[1] for rings in rings_by_code.values() for r in rings for p in r]
    lon0, lon1, lat0, lat1 = min(lons), max(lons), min(lats), max(lats)
    k = WIDTH / (lon1 - lon0)
    cos = math.cos(math.radians((lat0 + lat1) / 2))
    height = (lat1 - lat0) * k / cos
    def proj(p):
        return f"{(p[0] - lon0) * k:.1f},{(lat1 - p[1]) * k / cos:.1f}"
    out = {}
    for code, rings in rings_by_code.items():
        out[code] = "".join("M" + "L".join(proj(p) for p in r) + "Z" for r in rings)
    return out, f"0 0 {WIDTH:.0f} {height:.0f}"


def _geometries(topo: dict) -> dict[str, list[list[int]]]:
    """{cod6: list of rings, each a list of signed arc indices}."""
    out = {}
    obj = next(iter(topo["objects"].values()))
    for g in obj["geometries"]:
        rings = g["arcs"] if g["type"] == "Polygon" else [ring for poly in g["arcs"] for ring in poly]
        out[str(g["properties"]["codarea"])[:6]] = rings
    return out


def _int_arcs(topo: dict) -> list[list[tuple[int, int]]]:
    """Arcs in quantized integer coordinates (exact end points, for stitching)."""
    out = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x, y))
        out.append(pts)
    return out


def group_paths(group_of: dict[str, str]) -> tuple[dict[str, str], str]:
    """{group key: SVG path of the dissolved outline}, viewBox (the same projection and viewBox as paths()).
    group_of maps each of the 184 municipality codes (6 digits) to its group (ADS or SR name)."""
    raw = TOPO.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise Parou(f"{TOPO.name}: o arquivo da malha foi alterado (SHA-256 diferente do original)")
    topo = json.loads(raw)
    geoms = _geometries(topo)
    if set(geoms) != set(group_of):
        raise Parou("malha: municípios da malha diferentes dos da lista de grupos")
    iarcs = _int_arcs(topo)
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    _, vb = paths()
    # same projection as paths(): recompute its parameters from the whole mesh
    farcs = _arcs(topo)
    pts = [p for rings in geoms.values() for r in rings for p in _ring(farcs, r)]
    lon0, lon1 = min(p[0] for p in pts), max(p[0] for p in pts)
    lat0, lat1 = min(p[1] for p in pts), max(p[1] for p in pts)
    k = WIDTH / (lon1 - lon0)
    cos = math.cos(math.radians((lat0 + lat1) / 2))

    def proj(q):
        lon, lat = q[0] * sx + tx, q[1] * sy + ty
        return f"{(lon - lon0) * k:.1f},{(lat1 - lat) * k / cos:.1f}"

    members: dict[str, list[str]] = {}
    for cod, grp in group_of.items():
        members.setdefault(grp, []).append(cod)
    out = {}
    for grp, cods in members.items():
        use: dict[int, list[int]] = {}
        for cod in cods:
            for ring in geoms[cod]:
                for i in ring:
                    use.setdefault(i if i >= 0 else ~i, []).append(i)
        outline = [refs[0] for refs in use.values() if len(refs) == 1]
        if any(len(refs) > 2 for refs in use.values()):
            raise Parou(f"malha: arco usado mais de duas vezes no grupo {grp}")
        seg = {i: (iarcs[i] if i >= 0 else list(reversed(iarcs[~i]))) for i in outline}
        starts: dict[tuple, list[int]] = {}
        for i, a in seg.items():
            starts.setdefault(a[0], []).append(i)
        left = set(seg)
        rings = []
        while left:
            i = min(left)
            first = seg[i][0]
            ring = list(seg[i])
            left.discard(i)
            starts[seg[i][0]].remove(i)
            while ring[-1] != first:
                nxt = starts.get(ring[-1])
                if not nxt:
                    raise Parou(f"malha: contorno aberto no grupo {grp}")
                j = nxt.pop()
                left.discard(j)
                ring += seg[j][1:]
            rings.append(ring)
        out[grp] = "".join("M" + "L".join(proj(q) for q in r) + "Z" for r in rings)
    return out, vb
