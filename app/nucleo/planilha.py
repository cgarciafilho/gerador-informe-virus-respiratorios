"""A planilha de quem redige o informe: tabelas_do_informe.xlsx.

Uma planilha só, com sumário de links, nomes por extenso, "SE 47/2026", número e % lado a lado (o denominador escrito no
subtítulo de cada aba), as quatro últimas semanas em cinza e itálico, total em negrito e escala de cor por coluna nas %.
Lê só o que a rodada já gravou nos .json (numeros, series, tabelas auxiliares): nenhuma contagem nova; as % e as variações
são divisões desses números. Os .json não mudam.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink

from . import figuras, imagem

NOME = "tabelas_do_informe.xlsx"

VIRUS_GAL = [("flu_a", "Influenza A"), ("flu_b", "Influenza B"), ("sars2", "SARS-CoV-2"), ("vsr", "VSR"), ("rino", "Rinovírus"),
             ("adeno", "Adenovírus"), ("mpv", "Metapneumovírus")]
VIRUS_SRAG = [("covid" if k == "sars2" else k, n) for k, n in VIRUS_GAL]
CLASSE = [("influenza", "Influenza"), ("covid19", "COVID-19"), ("outro_virus", "Outro vírus respiratório"),
          ("outro_agente", "Outro agente etiológico"), ("nao_especificado", "Não especificada"), ("em_investigacao", "Em investigação")]
FAIXA = {"1 a 4": "1 a 4 anos", "5 a 9": "5 a 9 anos", "10 a 19": "10 a 19 anos", "20 a 29": "20 a 29 anos", "30 a 39": "30 a 39 anos",
         "40 a 49": "40 a 49 anos", "50 a 59": "50 a 59 anos", "60 a 69": "60 a 69 anos", "70+": "70 anos ou mais"}
JANELA = [("atual", "Quatro últimas semanas"), ("anterior", "Quatro semanas anteriores"), ("ano_anterior", "Mesmas semanas do ano anterior")]

AZUL, AZUL_CLARO, CINZA, ZEBRA, TEXTO2 = "1F4E79", "DDEBF7", "E7E6E6", "F5F8FC", "595959"
INT, PCT, VAR = "#,##0", "0.0%", "+0.0%;-0.0%;0.0%"
_fina = Side(style="thin", color="BFBFBF")


def se(wk) -> str:
    wk = int(wk)
    return f"SE {wk % 100:02d}/{wk // 100}"


def data(iso: str) -> str:
    a, m, d = str(iso)[:10].split("-")
    return f"{d}/{m}/{a}"


def _div(a, b):
    return a / b if b else None


def _var(a, b):
    return a / b - 1 if b else None


def legivel(texto: str) -> str:
    """O texto "o que é" dos números, com os nomes por extenso (só na planilha; os .json ficam como estão)."""
    t = re.sub(r"\b(20\d\d)(\d\d)\b", lambda m: f"SE {m.group(2)}/{m.group(1)}", texto)
    t = re.sub(r"SE (\d+) de (20\d\d)", lambda m: f"SE {int(m.group(1)):02d}/{m.group(2)}", t)
    for k, n in VIRUS_GAL + [("covid", "SARS-CoV-2")]:
        t = re.sub(rf"\b{k}\b", n, t)
    for k, n in CLASSE:
        t = re.sub(rf"\b{k}\b", n.lower() if k != "covid19" else n, t)
    t = t.replace("sexo M", "sexo masculino").replace("sexo F", "sexo feminino").replace("de 70+", "de 70 anos ou mais")
    t = t.replace(", min de", ", menor de").replace(", max de", ", maior de")
    return t


TEMA = [("gal.", "GAL"), ("srag4.", "SRAG, quatro últimas semanas"), ("srag.", "SRAG, período"), ("janela.", "Janelas de quatro semanas"),
        ("cresce.", "Atraso de digitação"), ("grav.", "Gravidade"), ("obitos.", "Óbitos")]


def tema(chave: str) -> str:
    return next((n for p, n in TEMA if chave.startswith(p)), "")


class Aba:
    """Uma aba: título, subtítulo, link de volta ao sumário e blocos de tabela, um abaixo do outro."""

    def __init__(self, wb: Workbook, nome: str, titulo: str, subtitulo: str, sumario: str | None):
        self.ws = wb.create_sheet(nome)
        self.ws.sheet_view.showGridLines = False
        self.ws["A1"] = titulo
        self.ws["A1"].font = Font(bold=True, size=14, color=AZUL)
        self.ws["A2"] = subtitulo
        self.ws["A2"].font = Font(italic=True, size=10, color=TEXTO2)
        if sumario:
            c = self.ws["A3"]
            c.value, c.hyperlink, c.style = "← voltar ao sumário", Hyperlink(ref="A3", location=f"'{sumario}'!A1"), "Hyperlink"
        self.linha = 5
        self.larg: dict[int, float] = {}
        self.grupos: list[tuple[int, int, str]] = []

    def nota(self, texto: str, negrito: bool = False) -> None:
        c = self.ws.cell(self.linha, 1, texto)
        c.font = Font(bold=negrito, italic=not negrito, size=10, color=AZUL if negrito else TEXTO2)
        self.linha += 1

    def tabela(self, grupos: list[tuple[str, int]], cols: list[str], linhas: list[list], formatos: list[str], *, pct: list[int] = (),
               var: list[int] = (), cinza: set[int] = frozenset(), total: bool = False, congela: bool = False, direita: list[int] = ()) -> None:
        """grupos: [(rótulo, colunas)] na primeira linha do cabeçalho; cols: rótulos da segunda; pct e var: colunas (base 1) com escala de cor."""
        ws, r0 = self.ws, self.linha
        if any(g for g, _ in grupos):
            c = 1
            for g, n in grupos:
                ws.cell(r0, c, g or None)
                if g:
                    self.grupos.append((c, n, g))
                if n > 1:
                    ws.merge_cells(start_row=r0, start_column=c, end_row=r0, end_column=c + n - 1)
                for k in range(c, c + n):
                    x = ws.cell(r0, k)
                    x.fill, x.font = PatternFill("solid", fgColor=AZUL), Font(bold=True, color="FFFFFF")
                    x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                c += n
            ws.row_dimensions[r0].height = 45 if any(len(g) > 14 for g, _ in grupos) else 30
            r0 += 1
        for k, lab in enumerate(cols, 1):
            x = ws.cell(r0, k, lab)
            x.fill, x.font = PatternFill("solid", fgColor=AZUL_CLARO), Font(bold=True, color=AZUL)
            x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            palavras = str(lab).split() or [""]
            self.larg[k] = max(self.larg.get(k, 0), min(max(round(max(len(w) for w in palavras) * 1.2) + 3, len(str(lab)) // 2 + 4), 40))
        ws.row_dimensions[r0].height = 45 if any(len(str(x)) > 12 for x in cols) else 30
        d0 = r0 + 1
        for i, valores in enumerate(linhas):
            r = d0 + i
            ultima = total and i == len(linhas) - 1
            for k, v in enumerate(valores, 1):
                x = ws.cell(r, k, v)
                x.number_format = formatos[k - 1]
                x.border = Border(bottom=_fina, top=Side(style="medium", color=AZUL) if ultima else None)
                if k > 1 and formatos[k - 1] != "@":
                    x.alignment = Alignment(horizontal="right")
                if ultima:
                    x.font = Font(bold=True)
                elif i in cinza:
                    x.fill, x.font = PatternFill("solid", fgColor=CINZA), Font(italic=True, color=TEXTO2)
                elif i % 2:
                    x.fill = PatternFill("solid", fgColor=ZEBRA)
                if k in direita:
                    x.alignment = Alignment(horizontal="right")
                if formatos[k - 1] == "@":
                    w = min(len(str(v or "")) + 2, 60)
                elif isinstance(v, int):
                    w = len(f"{v:,}") + 3 + (1 if ultima else 0)
                else:
                    w = 9
                self.larg[k] = max(self.larg.get(k, 0), w)
        fim = d0 + len(linhas) - 1 - (1 if total else 0)
        if fim >= d0:
            for k in pct:
                L = get_column_letter(k)
                ws.conditional_formatting.add(f"{L}{d0}:{L}{fim}", ColorScaleRule(start_type="num", start_value=0, start_color="FFFFFF",
                                                                                   end_type="max", end_color="F4B183"))
            for k in var:
                L = get_column_letter(k)
                ws.conditional_formatting.add(f"{L}{d0}:{L}{fim}", ColorScaleRule(start_type="min", start_color="9DC3E6", mid_type="num",
                                                                                   mid_value=0, mid_color="FFFFFF", end_type="max", end_color="F4B183"))
        if congela:
            ws.freeze_panes = ws.cell(d0, 2)
        self.linha = d0 + len(linhas) + 1

    def fechar(self) -> None:
        for c, n, g in self.grupos:                     # rótulo agrupado: a palavra mais longa cabe na soma das colunas
            falta = round(max(len(w) for w in g.split()) * 1.2) + 3 - sum(self.larg.get(k, 9) for k in range(c, c + n))
            if falta > 0:
                for k in range(c, c + n):
                    self.larg[k] = self.larg.get(k, 9) + falta / n
        for k, w in self.larg.items():
            self.ws.column_dimensions[get_column_letter(k)].width = w
        ps = self.ws.page_setup
        ps.orientation, ps.fitToWidth, ps.fitToHeight = "landscape", 1, 0
        self.ws.sheet_properties.pageSetUpPr.fitToPage = True


def _n_pct(n, den):
    return [n, _div(n, den)]


class _Png(Image):
    """PNG já pronto (desenhado pelo próprio programa), sem Pillow: o openpyxl só precisa dos bytes e do tamanho de exibição."""

    def __init__(self, dados: bytes, largura: int):
        w, h = struct.unpack(">II", dados[16:24])
        self.ref, self._dados, self.format = None, dados, "png"
        self.width, self.height = largura, round(h * largura / w)

    def _data(self) -> bytes:
        return self._dados


def _imagem(a: "Aba", dados: bytes, largura: int, coluna: int | None = None) -> None:
    """Abaixo do que já está na aba (coluna None: a tabela vem depois) ou ao lado, a partir da coluna dada."""
    img = _Png(dados, largura)
    a.ws.add_image(img, f"{get_column_letter(coluna or 1)}{a.linha}")
    if coluna is None:
        a.linha += -(-img.height // 20) + 1


def grafico(itens: list[tuple[str, str, str, int, float | None]], eixo: str) -> bytes:
    """Barras das abas das quatro semanas: cores das figuras do informe, do maior para o menor (usuário, 21/12; empate na ordem das figuras)."""
    return imagem.png(figuras.barras(itens, eixo, ordenar=True))


COR_CLASSE = {k: c for k, _, c in figuras.CLASSE}
COR_VIRUS = {k: c for k, _, c in figuras.SRAG_VIRUS}


def resumo_unidades(unidades: list[dict], ano: int, last4: list[int]) -> list[dict]:
    """Uma linha por unidade: ano e quatro últimas semanas (as do ano do informe), vírus mais frequente no ano (empates juntos),
    última semana com ficha e com resultado. Só somas da tabela por unidade."""
    l4 = {w % 100 for w in last4 if w // 100 == ano}
    out = []
    for u in unidades:
        S = {int(k): v for k, v in u["semanas"].items()}
        soma = lambda c, ws: sum(S[w][c] for w in ws)
        v = {k: soma(k, S) for k, _ in VIRUS_GAL + [("outro", "Outro vírus")]}
        top = max(v.values())
        com = [w for w in S if S[w]["analisadas"]]
        out.append(dict(unidade=u["unidade"], sr=u["sr"], fichas=soma("fichas", S), analisadas=soma("analisadas", S), positivas=soma("positivas", S),
                        fichas4=soma("fichas", S.keys() & l4), analisadas4=soma("analisadas", S.keys() & l4), positivas4=soma("positivas", S.keys() & l4),
                        mais=", ".join(n for k, n in VIRUS_GAL + [("outro", "Outro vírus")] if top and v[k] == top) or "—",
                        ultima_ficha=max(S) if S else None, ultimo_resultado=max(com) if com else None))
    return out


def gravar(destino: Path, numeros: dict, series: dict, aux: dict, figuras_png: dict[int, bytes] | None = None,
           regioes_png: dict[str, dict[int, bytes]] | None = None, sentinela_png: dict[str, bytes] | None = None) -> None:
    S, T = series, aux["tabelas"]
    weeks, last4 = [int(w) for w in S["weeks"]], [int(w) for w in S["last4"]]
    periodo, quatro = f"{se(weeks[0])} a {se(weeks[-1])}", f"{se(last4[0])} a {se(last4[-1])}"
    gal, classe, virus = ({int(k): v for k, v in S[n].items()} for n in ("gal", "classe", "virus"))
    obitos = {int(k): v for k, v in T["obitos"].items()}
    cinza_de = lambda ws_: {i for i, w in enumerate(ws_) if w in last4}
    figuras_png = figuras_png or {}
    sentinela_png = sentinela_png or {}

    def png90(dados):
        return round(struct.unpack(">I", dados[16:20])[0] / imagem.ZOOM * 0.9)
    TIT = {1: f"GAL: amostras analisadas e positividade por semana de coleta, {periodo}",
           2: f"GAL: vírus entre as amostras positivas, por semana de coleta, {periodo}",
           3: f"Casos de SRAG por semana de início dos sintomas e classificação final, {periodo}",
           4: f"Casos de SRAG com vírus identificado por RT-PCR, por semana de início dos sintomas, {periodo}",
           5: f"Casos de SRAG por faixa etária e sexo, {quatro}",
           6: f"Casos de SRAG por município de residência, {quatro}"}

    wb = Workbook()
    wb.remove(wb.active)
    SUM = "Sumário"
    sumario: list[tuple[str, str, str, str]] = []
    secao = [""]

    def aba(nome, titulo, subtitulo, uso):
        sumario.append((secao[0], nome, titulo, uso))
        return Aba(wb, nome, titulo, subtitulo, SUM)

    def figura(a, n):                                  # 90% do tamanho de desenho (as figuras têm larguras diferentes)
        if n in figuras_png:
            _imagem(a, figuras_png[n], round(struct.unpack(">I", figuras_png[n][16:20])[0] / imagem.ZOOM * 0.9))

    nv = 1 + len(VIRUS_GAL)

    def gal_tab(nome, titulo, linhas_, cab, uso="Texto"):
        a = aba(nome, titulo, "Residentes no Ceará, semana de coleta. Positividade = amostras com o vírus ÷ amostras analisadas da linha.", uso)
        ls = [[r["nome"], r["amostras"], *_n_pct(r["positivas"], r["amostras"])] + sum((_n_pct(r[k], r["amostras"]) for k, _ in VIRUS_GAL), [])
              for r in linhas_]
        a.tabela([("", 2), ("Algum vírus", 2)] + [(n, 2) for _, n in VIRUS_GAL], [cab, "Amostras"]
                 + ["n", "% posit."] * nv, ls, ["@", INT] + [INT, PCT] * nv, pct=[4 + 2 * j for j in range(nv)], total=linhas_[-1].get("nome") == "Ceará")
        a.fechar()

    # ================================================================ 1. Vigilância laboratorial (GAL)
    secao[0] = "1. Vigilância laboratorial (GAL)"
    a = aba("Fig 1 GAL positividade", TIT[1],
            "Residentes no Ceará. Positividade = amostras com o vírus ÷ amostras analisadas na semana.", "figura_1")
    figura(a, 1)
    linhas = [[se(w), gal[w]["amostras"], *_n_pct(gal[w]["positivas"], gal[w]["amostras"])]
              + sum((_n_pct(gal[w][k], gal[w]["amostras"]) for k, _ in VIRUS_GAL), []) for w in weeks]
    tot = {k: sum(gal[w][k] for w in weeks) for k in gal[weeks[0]]}
    linhas.append(["Total", tot["amostras"], *_n_pct(tot["positivas"], tot["amostras"])] + sum((_n_pct(tot[k], tot["amostras"]) for k, _ in VIRUS_GAL), []))
    a.tabela([("", 2), ("Algum vírus", 2)] + [(n, 2) for _, n in VIRUS_GAL], ["Semana", "Amostras"] + ["n", "% posit."] * nv, linhas,
             ["@", INT] + [INT, PCT] * nv, pct=[4 + 2 * j for j in range(nv)], cinza=cinza_de(weeks), total=True)
    a.fechar()

    a = aba("Fig 2 GAL entre positivas", TIT[2],
            "Residentes no Ceará. % = amostras com o vírus ÷ amostras positivas na semana (uma amostra pode ter mais de um vírus).", "figura_2")
    figura(a, 2)
    linhas = [[se(w), gal[w]["positivas"]] + sum((_n_pct(gal[w][k], gal[w]["positivas"]) for k, _ in VIRUS_GAL), []) for w in weeks]
    linhas.append(["Total", tot["positivas"]] + sum((_n_pct(tot[k], tot["positivas"]) for k, _ in VIRUS_GAL), []))
    a.tabela([("", 2)] + [(n, 2) for _, n in VIRUS_GAL], ["Semana", "Positivas"] + ["n", "% das posit."] * len(VIRUS_GAL), linhas,
             ["@", INT] + [INT, PCT] * len(VIRUS_GAL), pct=[4 + 2 * j for j in range(len(VIRUS_GAL))], cinza=cinza_de(weeks), total=True)
    a.fechar()

    jan = [dict(nome=f"{lab} ({se(v['semanas'][0])} a {se(v['semanas'][-1])})", **{k: x for k, x in v.items() if k != "semanas"})
           for k0, lab in JANELA for kk, v in T["gal_janelas"].items() if kk == k0]
    gal_tab("GAL nas três janelas", "GAL nas quatro últimas semanas, nas quatro anteriores e nas mesmas semanas do ano anterior", jan, "Janela")
    gal_tab("GAL 4 sem por idade", f"GAL por faixa etária, {quatro}", T["gal_idade"] + [T["gal_total"]], "Faixa etária")
    gal_tab("GAL 4 sem por região", f"GAL por região de saúde, {quatro}", T["gal_sr"] + [T["gal_total"]], "Região de saúde")

    # ================================================================ 2. SRAG
    secao[0] = "2. Síndrome respiratória aguda grave (SRAG)"
    a = aba("Fig 3 SRAG classificação", TIT[3],
            "Residentes no Ceará. % = parte dos casos da semana.", "figura_3")
    figura(a, 3)
    linhas = []
    for w in weeks:
        n = sum(classe[w].values())
        linhas.append([se(w), n] + sum((_n_pct(classe[w][k], n) for k, _ in CLASSE), []))
    tc = {k: sum(classe[w][k] for w in weeks) for k, _ in CLASSE}
    ntc = sum(tc.values())
    linhas.append(["Total", ntc] + sum((_n_pct(tc[k], ntc) for k, _ in CLASSE), []))
    a.tabela([("", 2)] + [(n, 2) for _, n in CLASSE], ["Semana", "Casos"] + ["n", "%"] * len(CLASSE), linhas, ["@", INT] + [INT, PCT] * len(CLASSE),
             pct=[4 + 2 * j for j in range(len(CLASSE))], cinza=cinza_de(weeks), total=True)
    a.fechar()

    c4 = {k: sum(classe[w][k] for w in last4) for k, _ in CLASSE}
    nc4 = sum(c4.values())
    a = aba("SRAG classificação 4 sem", f"Casos de SRAG por classificação final, {quatro}",
            f"Residentes no Ceará, semana de início dos sintomas. % = parte dos {nc4} casos das quatro semanas, que ainda recebem fichas atrasadas.", "Texto")
    _imagem(a, grafico([(k, n, COR_CLASSE[k], c4[k], 100 * _div(c4[k], nc4) if nc4 else None) for k, n in CLASSE], "Casos de SRAG"), 620, coluna=5)
    a.tabela([], ["Classificação", "Casos", "% dos casos"], [[n, *_n_pct(c4[k], nc4)] for k, n in CLASSE] + [["Total", nc4, _div(nc4, nc4)]],
             ["@", INT, PCT], pct=[3], total=True)
    a.fechar()

    a = aba("Fig 4 SRAG vírus", TIT[4],
            "Residentes no Ceará. Com algum vírus: % dos casos da semana. Cada vírus: % dos casos com algum vírus. Vírus identificados = número sobre "
            "a barra (soma dos sete vírus; um caso com dois vírus conta duas vezes).", "figura_4")
    figura(a, 4)
    cv = {int(w): v for w, v in T["com_virus_semana"].items()}

    def linha_virus(nome, casos, com, v):
        return [nome, casos, *_n_pct(com, casos), sum(v.values())] + sum((_n_pct(v[k], com) for k, _ in VIRUS_SRAG), [])
    linhas = [linha_virus(se(w), sum(classe[w].values()), cv[w], virus[w]) for w in weeks]
    linhas.append(linha_virus("Total", ntc, sum(cv.values()), {k: sum(virus[w][k] for w in weeks) for k, _ in VIRUS_SRAG}))
    a.nota("\"Com algum vírus\" conta também a ficha com teste de antígeno positivo, encerrada como COVID-19 ou com vírus fora dos sete; por isso pode "
           "ser maior que \"Vírus identificados\", que só conta os sete vírus por RT-PCR.")
    a.tabela([("", 2), ("Com algum vírus", 2), ("", 1)] + [(n, 2) for _, n in VIRUS_SRAG],
             ["Semana", "Casos", "n", "% dos casos", "Vírus identificados"] + ["n", "%"] * len(VIRUS_SRAG), linhas,
             ["@", INT, INT, PCT, INT] + [INT, PCT] * len(VIRUS_SRAG), pct=[4] + [7 + 2 * j for j in range(len(VIRUS_SRAG))],
             cinza=cinza_de(weeks), total=True)
    a.fechar()

    cv4 = T["virus_total"]["com_virus"]
    v4 = {k: sum(virus[w][k] for w in last4) for k, _ in VIRUS_SRAG}
    a = aba("SRAG vírus 4 sem", f"Casos de SRAG com vírus identificado por RT-PCR, {quatro}",
            f"Residentes no Ceará. % = parte dos {cv4} casos com algum vírus (um caso pode ter mais de um vírus; a soma passa de 100%).", "Texto")
    _imagem(a, grafico([(k, n, COR_VIRUS[k], v4[k], 100 * _div(v4[k], cv4) if cv4 else None) for k, n in VIRUS_SRAG], "Casos de SRAG com o vírus"),
            620, coluna=5)
    a.tabela([], ["Vírus", "Casos", "% dos casos com vírus"], [[n, *_n_pct(v4[k], cv4)] for k, n in VIRUS_SRAG], ["@", INT, PCT], pct=[3])
    a.fechar()

    n4 = numeros["srag4.casos"]["valor"]
    a = aba("Fig 5 Idade e sexo", TIT[5],
            f"Residentes no Ceará. % = parte dos {n4} casos das quatro semanas.", "figura_5")
    figura(a, 5)
    linhas = []
    for b, r in S["idade"].items():
        linhas.append([FAIXA.get(b, b), *_n_pct(r["F"], n4), *_n_pct(r["M"], n4), *_n_pct(r["F"] + r["M"], n4)])
    if S["idade_fora"]:
        linhas.append(["Sem sexo ou idade", None, None, None, None, *_n_pct(S["idade_fora"], n4)])
    fF, fM = sum(r["F"] for r in S["idade"].values()), sum(r["M"] for r in S["idade"].values())
    linhas.append(["Total", *_n_pct(fF, n4), *_n_pct(fM, n4), *_n_pct(fF + fM + S["idade_fora"], n4)])
    a.tabela([("", 1), ("Feminino", 2), ("Masculino", 2), ("Total", 2)], ["Faixa etária", "n", "%", "n", "%", "n", "%"], linhas,
             ["@"] + [INT, PCT] * 3, pct=[3, 5, 7], total=True)
    a.fechar()

    mun4 = sorted((m for m in T["municipios"] if m["casos4"]), key=lambda m: (-m["casos4"], m["nome"]))
    a = aba("Fig 6 Municípios 4 sem", TIT[6],
            f"Só municípios com caso, do maior para o menor. % = parte dos {n4} casos das quatro semanas.", "figura_6")
    figura(a, 6)
    linhas = [[m["nome"], m["ads"], m["sr"], *_n_pct(m["casos4"], n4)] for m in mun4]
    linhas.append([f"Total ({len(mun4)} municípios)", "", "", *_n_pct(sum(m["casos4"] for m in mun4), n4)])
    a.tabela([], ["Município", "Área descentralizada", "Região de saúde", "Casos", "%"], linhas, ["@", "@", "@", INT, PCT], pct=[5], total=True)
    a.fechar()

    vt = T["virus_idade"] + [T["virus_total"]]
    a = aba("SRAG vírus por idade", f"Casos de SRAG com vírus identificado por RT-PCR, por faixa etária, {quatro}",
            "Residentes no Ceará. Com algum vírus: % dos casos da faixa. Cada vírus: % dos casos com algum vírus da faixa.", "Texto")
    ls = [[r["nome"], r["casos"], *_n_pct(r["com_virus"], r["casos"])] + sum((_n_pct(r[k], r["com_virus"]) for k, _ in VIRUS_SRAG), []) for r in vt]
    a.tabela([("", 2), ("Com algum vírus", 2)] + [(n, 2) for _, n in VIRUS_SRAG], ["Faixa etária", "Casos"] + ["n", "%"] * (1 + len(VIRUS_SRAG)), ls,
             ["@", INT] + [INT, PCT] * (1 + len(VIRUS_SRAG)), pct=[4 + 2 * j for j in range(1 + len(VIRUS_SRAG))], total=True)
    a.fechar()

    anos = list(T["anos"])
    a = aba("Casos por ano", "Casos de SRAG por semana de início dos sintomas, um ano por coluna",
            "Residentes no Ceará. Para comparar a mesma semana entre os anos; o ano do informe ainda recebe fichas nas últimas semanas.", "Texto")
    linhas = [[f"SE {s:02d}"] + [T["anos"][y].get(str(s)) for y in anos] for s in range(1, 54) if any(str(s) in T["anos"][y] for y in anos)]
    a.tabela([], ["Semana"] + anos, linhas, ["@"] + [INT] * len(anos), congela=True)
    a.fechar()

    a = aba("Atraso de digitação", f"Quanto a contagem de quatro semanas cresceu depois de {aux['atraso_dias']} dia(s) do fim da janela",
            "Janelas antigas: casos digitados no prazo × casos de hoje. Serve para ler as quatro últimas semanas, que ainda vão crescer.", "Texto")
    linhas = [[se(r["fim_se"]), r["no_prazo"], r["hoje"], r["razao"] - 1] for r in T["atraso"]]
    a.tabela([], ["Janela terminada na", "Casos digitados no prazo", "Casos hoje", "Crescimento"], linhas, ["@", INT, INT, VAR], pct=[4])
    a.fechar()

    J = T["janelas_def"]
    a = aba("Janelas por região", "Casos de SRAG em três janelas de quatro semanas, com o mesmo atraso de digitação",
            f"Quatro últimas semanas: até {data(J['atual']['fim'])}, digitadas até {data(J['atual']['digitado_ate'])}. Quatro anteriores: até "
            f"{data(J['anterior']['fim'])}, digitadas até {data(J['anterior']['digitado_ate'])}. Ano anterior: até {data(J['ano_anterior']['fim'])}, "
            f"digitadas até {data(J['ano_anterior']['digitado_ate'])}.",
            "Texto")
    a.nota("Variação = (quatro últimas ÷ janela de comparação) − 1. Com poucos casos, a variação muda muito com um caso a mais ou a menos.")
    a.linha += 1
    cab = ["Nome", "Região de saúde", "Quatro últimas semanas", "Quatro anteriores", "Ano anterior", "Variação × anteriores", "Variação × ano anterior", "População"]
    row = lambda r, sr: [r["nome"], sr, r["atual"], r["anterior"], r["ano_anterior"], _var(r["atual"], r["anterior"]), _var(r["atual"], r["ano_anterior"]), r["pop"]]
    fm = ["@", "@", INT, INT, INT, VAR, VAR, INT]
    a.nota("Ceará e regiões de saúde", True)
    a.tabela([], cab, [row(r, "") for r in T["janelas_sr"]] + [row(T["janelas_total"], "")], fm, var=[6, 7], total=True)
    a.nota("Áreas descentralizadas", True)
    a.tabela([], cab, [row(r, r["sr"]) for r in T["janelas_ads"]], fm, var=[6, 7])
    a.fechar()

    # ================================================================ 3. Gravidade e óbitos
    secao[0] = "3. Gravidade e óbitos"

    def grav_tab(nome, titulo, linhas_, rot, nomes=None):
        a = aba(nome, titulo, "% = parte de todos os casos da linha, com e sem o campo preenchido (é um piso). \"Sem inf.\" mostra quanto falta.", "Texto")
        ls = []
        for r in linhas_:
            n = r["casos"]
            ls.append([(nomes or {}).get(r["nome"], r["nome"]), n, *_n_pct(r["uti"], n), *_n_pct(r["uti_sem"], n), *_n_pct(r["vi"], n), *_n_pct(r["vni"], n),
                       *_n_pct(r["ven_sem"], n), *_n_pct(r["obito"], n), *_n_pct(r["obito_outras"], n), *_n_pct(r["evo_sem"], n)])
        a.tabela([("", 2), ("Internação em UTI", 4), ("Suporte ventilatório", 6), ("Evolução", 6)],
                 [rot, "Casos", "UTI", "%", "Sem inf.", "%", "Invasivo", "%", "Não invasivo", "%", "Sem inf.", "%",
                  "Óbito por SRAG", "%", "Óbito por outras causas", "%", "Sem inf.", "%"], ls, ["@", INT] + [INT, PCT] * 8, pct=[4, 8, 10, 14, 16], total=True)
        a.fechar()

    grav_tab("Gravidade por classificação", f"Gravidade dos casos de SRAG por classificação final, {periodo}", T["gravidade_classe"] + [T["gravidade_total"]],
             "Classificação", dict(CLASSE))
    grav_tab("Gravidade por idade", f"Gravidade dos casos de SRAG por faixa etária, {periodo}", T["gravidade_idade"] + [T["gravidade_total"]], "Faixa etária")

    ow = [w for w in weeks if w in obitos]
    a = aba("Óbitos por semana", f"Óbitos por SRAG por semana do óbito e classificação final, {periodo}",
            "Residentes no Ceará. % = parte dos óbitos da semana.", "Texto")
    linhas = []
    for w in ow:
        n = sum(obitos[w].values())
        linhas.append([se(w), n] + sum((_n_pct(obitos[w][k], n) for k, _ in CLASSE), []))
    to = {k: sum(obitos[w][k] for w in ow) for k, _ in CLASSE}
    nto = sum(to.values())
    linhas.append(["Total", nto] + sum((_n_pct(to[k], nto) for k, _ in CLASSE), []))
    a.tabela([("", 2)] + [(n, 2) for _, n in CLASSE], ["Semana", "Óbitos"] + ["n", "%"] * len(CLASSE), linhas, ["@", INT] + [INT, PCT] * len(CLASSE),
             pct=[4 + 2 * j for j in range(len(CLASSE))], cinza=cinza_de(ow), total=True, congela=True)
    a.fechar()

    o4 = {k: sum(obitos[w][k] for w in last4 if w in obitos) for k, _ in CLASSE}
    no4 = sum(o4.values())
    a = aba("Óbitos 4 sem", f"Óbitos por SRAG por classificação final, {quatro} (semana do óbito)",
            f"Residentes no Ceará. % = parte dos {no4} óbitos das quatro semanas, que ainda recebem fichas e evoluções atrasadas.", "Texto")
    _imagem(a, grafico([(k, n, COR_CLASSE[k], o4[k], 100 * _div(o4[k], no4) if no4 else None) for k, n in CLASSE], "Óbitos por SRAG"), 620, coluna=5)
    a.tabela([], ["Classificação", "Óbitos", "% dos óbitos"], [[n, *_n_pct(o4[k], no4)] for k, n in CLASSE] + [["Total", no4, _div(no4, no4)]],
             ["@", INT, PCT], pct=[3], total=True)
    a.fechar()

    oi = T["obitos_idade"]
    noi = sum(r["obitos"] for r in oi)
    a = aba("Óbitos por idade", f"Óbitos por SRAG por faixa etária, {periodo} (semana do óbito)",
            f"% = parte dos {noi} óbitos. Óbitos do período sem data do óbito, fora da tabela: {T['obitos_sem_data']}.", "Texto")
    a.tabela([], ["Faixa etária", "Óbitos", "%"], [[r["nome"], *_n_pct(r["obitos"], noi)] for r in oi] + [["Total", noi, _div(noi, noi)]],
             ["@", INT, PCT], pct=[3], total=True)
    a.fechar()

    # ================================================================ 4. Sentinela
    if T["sentinela"]:
        secao[0] = "4. Síndrome gripal: unidades sentinela"
        sem = {int(k): v for k, v in T["sentinela"]["semanas"].items()}
        a = aba("Sentinela por semana", f"Síndrome gripal nas unidades sentinela, {S['ano']}, por semana de início dos sintomas",
                f"Fichas digitadas até {data(T['sentinela']['ultima_digitacao'])}. Positividade = positivas ÷ fichas com resultado de RT-PCR. "
                "Sem resultado: aguardando, não realizado ou ignorado. Arquivos em figuras\\Sentinela.", "figuras\\Sentinela")
        if "semanas" in sentinela_png:
            _imagem(a, sentinela_png["semanas"], png90(sentinela_png["semanas"]))
        cols = list(next(iter(sem.values())))
        nomes = dict(fichas="Fichas", analisadas="Com resultado", positivas="Positivas", unidades="Unidades", **dict(VIRUS_GAL))
        a.tabela([], ["Semana"] + [nomes.get(c, c) for c in cols], [[se(w)] + [sem[w][c] for c in cols] for w in sem], ["@"] + [INT] * len(cols),
                 cinza=cinza_de(list(sem)), congela=True)
        a.fechar()
        if aux["sentinela_unidades"]:
            R = resumo_unidades(aux["sentinela_unidades"], S["ano"], last4)
            l4 = [w for w in last4 if w // 100 == S["ano"]]
            q4 = f"{se(l4[0])} a {se(l4[-1])}" if l4 else "—"
            a = aba("Sentinela, resumo por unidade", f"Síndrome gripal por unidade sentinela, {S['ano']}: resumo, calendário e mapa",
                    "Unidade pelo município e, quando há mais de uma no município, por letra. % positivas = positivas ÷ fichas com resultado. "
                    "Uma unidade não representa a região. Arquivos em figuras\\Sentinela.", "figuras\\Sentinela")
            pct = lambda n, d: _div(n, d) if d else "—"
            semana = lambda w: f"SE {w:02d}" if w else "—"
            a.tabela([("", 2), (f"Ano {S['ano']}", 4), (f"Quatro últimas semanas ({q4})", 4), ("", 3)],
                     ["Unidade", "Região de saúde", "Fichas", "Com resultado", "Positivas", "% positivas", "Fichas", "Com resultado", "Positivas", "% positivas",
                      "Vírus mais frequente no ano", "Última semana com ficha", "Última semana com resultado"],
                     [[r["unidade"], r["sr"], r["fichas"], r["analisadas"], r["positivas"], pct(r["positivas"], r["analisadas"]),
                       r["fichas4"], r["analisadas4"], r["positivas4"], pct(r["positivas4"], r["analisadas4"]), r["mais"],
                       semana(r["ultima_ficha"]), semana(r["ultimo_resultado"])] for r in R],
                     ["@", "@", INT, INT, INT, PCT, INT, INT, INT, PCT, "@", "@", "@"], pct=[6, 10])
            for chave, titulo in (("calendario", "Calendário: vírus detectados por unidade e semana de início dos sintomas"),
                                  ("mapa", "Mapa por trimestre epidemiológico: vírus detectados por unidade (o ponto é o centro do município)")):
                if chave in sentinela_png:
                    a.linha += 1
                    a.nota(titulo, True)
                    a.linha += 1
                    _imagem(a, sentinela_png[chave], png90(sentinela_png[chave]))
            a.fechar()
        a = aba("Sentinela por unidade", f"Síndrome gripal por unidade sentinela, {S['ano']}",
                "Unidade identificada pelo município e, quando há mais de uma no município, por letra. Formato provisório.", "Texto")
        linhas, cols = [], None
        for u in aux["sentinela_unidades"]:
            for w, r in u["semanas"].items():
                cols = cols or list(r)
                linhas.append([u["unidade"], u["mun"], u["sr"], f"SE {int(w):02d}"] + [r[c] for c in cols])
        nomes["outro"] = "Outro vírus"
        if linhas:
            a.tabela([], ["Unidade", "Município", "Região de saúde", "Semana"] + [nomes.get(c, c) for c in cols], linhas, ["@"] * 4 + [INT] * len(cols), congela=True)
        a.fechar()

    # ================================================================ 5. Consulta
    secao[0] = ("5" if T["sentinela"] else "4") + ". Consulta"
    a = aba("Números do texto", "Números que o texto do informe costuma citar",
            "Já arredondados como aparecem no texto. A regra de cada um está na aba \"Como foi calculado\".", "Texto")
    linhas = [[tema(k), legivel(v["o_que"]), v["texto"], v["num"], v["den"]] for k, v in numeros.items()]
    linhas += [[tema(k), legivel(v["o_que"]), v["texto"], v["num"], v["den"]] for k, v in aux["numeros"].items()]
    a.tabela([], ["Tema", "O que é", "Como aparece no texto", "Numerador", "Denominador"], linhas, ["@", "@", "@", INT, INT], congela=True, direita=[3])
    a.fechar()

    a = aba("Municípios", f"Os {len(T['municipios'])} municípios: casos de SRAG no período e nas quatro últimas semanas",
            f"Período: {periodo}. Quatro últimas semanas: {quatro}. Município de residência.", "Consulta")
    a.tabela([], ["Código IBGE", "Município", "Área descentralizada", "Região de saúde", "População", "Casos no período", "Casos nas 4 semanas"],
             [[m["cod"], m["nome"], m["ads"], m["sr"], m["pop"], m["casos_periodo"], m["casos4"]] for m in T["municipios"]],
             ["@", "@", "@", "@", INT, INT, INT], congela=True)
    a.fechar()

    a = aba("Como foi calculado", "Regra de cada número do texto", "Chave = nome do número nos arquivos .json, para quem confere com outro programa.", "Conferência")
    linhas = [[k, legivel(v["o_que"]), v["regra"], v["regra_den"]] for k, v in list(numeros.items()) + list(aux["numeros"].items())]
    a.tabela([], ["Chave", "O que é", "Regra do numerador", "Regra do denominador"], linhas, ["@"] * 4, congela=True)
    for k in (3, 4):
        a.larg[k] = 80
        for row in a.ws.iter_rows(min_row=7, min_col=k, max_col=k):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
    a.fechar()

    # ================================================================ figuras por região de saúde (só as figuras; usuário, 21/12)
    if regioes_png:
        secao[0] = ("6" if T["sentinela"] else "5") + ". Figuras por região de saúde"
        for r, imgs in regioes_png.items():
            a = aba(f"Região {r}", f"Região de saúde {r}: as seis figuras do informe",
                    f"Residentes nos municípios da região. Mesmas regras das figuras do estado, com eixo próprio a partir do zero. "
                    f"Os arquivos estão em figuras\\{r}.", f"figuras\\{r}")
            for n in range(1, 7):
                a.nota(f"Figura {n}. {TIT[n]}", True)
                a.linha += 1
                figura_ = imgs[n]
                _imagem(a, figura_, round(struct.unpack(">I", figura_[16:20])[0] / imagem.ZOOM * 0.9))
            a.fechar()

    # ================================================================ sumário (primeira aba), por seção
    ws = wb.create_sheet(SUM, 0)
    ws.sheet_view.showGridLines = False
    ws["A1"] = f"Informe de vírus respiratórios nº {S['numero']} — {se(S['ano'] * 100 + S['se'])}"
    ws["A1"].font = Font(bold=True, size=14, color=AZUL)
    ws["A2"] = f"SIVEP-Gripe: fichas digitadas até {data(S['ate'])}. GAL: resultados liberados até {data(S['ate_gal'])}. Período: {periodo}. Quatro últimas semanas: {quatro}."
    ws["A2"].font = Font(italic=True, size=10, color=TEXTO2)
    r = 4
    for k, lab in enumerate(["Aba (clique para abrir)", "O que tem", "Uso"], 1):
        c = ws.cell(r, k, lab)
        c.fill, c.font = PatternFill("solid", fgColor=AZUL), Font(bold=True, color="FFFFFF")
    atual = None
    for sec, nome, titulo, uso in sumario:
        if sec != atual:
            atual = sec
            r += 1
            for k in (1, 2, 3):
                ws.cell(r, k).fill = PatternFill("solid", fgColor=AZUL_CLARO)
            ws.cell(r, 1, sec).font = Font(bold=True, color=AZUL)
        r += 1
        c = ws.cell(r, 1, nome)
        c.hyperlink, c.style = Hyperlink(ref=c.coordinate, location=f"'{nome}'!A1"), "Hyperlink"
        c.alignment = Alignment(indent=1)
        ws.cell(r, 2, titulo)
        ws.cell(r, 3, uso)
        for k in (1, 2, 3):
            ws.cell(r, k).border = Border(bottom=_fina)
    r += 2
    ws.cell(r, 1, "Como ler").font = Font(bold=True, color=AZUL)
    for t in ("As seções seguem a ordem do informe. Nas abas Fig 1 a Fig 6, a figura desta rodada vem em cima e a tabela dela embaixo.",
              "Linhas em cinza e itálico: as quatro últimas semanas, que ainda recebem fichas e resultados atrasados.",
              "O subtítulo de cada aba diz sobre que total cada % foi calculada.",
              "Cor nas %: quanto mais escura, maior a % naquela coluna. Cada coluna tem a própria escala: a mesma cor em duas colunas não quer dizer a mesma %.",
              "Variação: laranja = aumento, azul = queda, branco = sem mudança.",
              "Linha em negrito no fim: total.",
              "\"Uso\": figura_1 a figura_6 são as imagens desta mesma rodada; \"Texto\" são números para a redação.",
              "Os arquivos .json têm o mesmo conteúdo, para outro programa ler."):
        r += 1
        ws.cell(r, 1, "• " + t)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 32, 95, 14
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.active = 0
    wb.save(destino)
