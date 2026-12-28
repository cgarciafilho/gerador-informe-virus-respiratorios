"""Testes do programa com arquivos inventados. Uso: python tests/testar.py   (sai com código 1 se algum falhar)

As contagens esperadas vêm das anotações do gerador (tests/inventar.py), não do programa.
"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "app"))
sys.path.insert(0, str(AQUI))

import inventar  # noqa: E402
import rodar_informe  # noqa: E402

FALHAS = []
BASE = ["--numero", "30", "--ano", "2026", "--se", "49", "--ate", "2026-12-16", "--ate-gal", "2026-12-15", "--rodada", "2026-12-16"]


def confere(ok: bool, o_que: str) -> None:
    print(("ok    " if ok else "FALHA ") + o_que)
    if not ok:
        FALHAS.append(o_que)


def rodar(pasta: Path, srag: list[Path], gal: list[Path], *mais: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = rodar_informe.main(BASE + ["--pasta", str(pasta), "--srag", *map(str, srag), "--gal", *map(str, gal), *mais])
    return rc, out.getvalue()


def ler(pasta: Path) -> tuple[dict, dict]:
    d = pasta / "saida" / "informe_30_2026-12-16"
    return json.loads((d / "numeros.json").read_text(encoding="utf-8")), json.loads((d / "series.json").read_text(encoding="utf-8"))


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="informe_teste_") as t:
        tmp = Path(t)
        ent = tmp / "entrada"
        ent.mkdir()
        srag, es = inventar.srag(ent)
        gal, eg = inventar.gal(ent)

        rc, txt = rodar(tmp / "a", srag, gal)
        confere(rc == 0, "T1 rodada completa termina sem parar")
        if rc:
            print(txt)
            return 1
        n, s = ler(tmp / "a")
        confere(n["srag.casos"]["valor"] == es["periodo"], f"T2 casos no período = esperado ({es['periodo']}): segunda ficha em 10 dias sai, em 60 dias fica")
        confere(n["srag4.casos"]["valor"] == es["quatro"], f"T3 casos nas quatro semanas = esperado ({es['quatro']}): outro estado e digitada depois do corte não contam")
        confere(n["gal.amostras"]["valor"] == eg["amostras"], f"T4 amostras = esperado ({eg['amostras']}): requisição com duas linhas e linha repetida em dois lotes contam uma vez; outro estado não conta")
        confere(n["gal.positivas"]["valor"] == eg["positivas"], f"T5 amostras positivas = esperado ({eg['positivas']})")
        confere(s["gal"]["202553"]["amostras"] == eg["se53"] == 21, "T6 exames da SE 53/2025 (28/12 a 03/01) ficam na SE 53")
        confere(sum(v["amostras"] for v in s["gal"].values()) == n["gal.amostras"]["valor"] and len(s["gal"]) == 54, "T7 série semanal do GAL: 54 semanas que somam o total")
        confere(sum(sum(v.values()) for v in s["classe"].values()) == n["srag.casos"]["valor"], "T8 série semanal de SRAG por classificação soma o total")
        confere(sum(s["mun"].values()) == n["srag4.casos"]["valor"], "T9 municípios somam os casos das quatro semanas")

        rc2, _ = rodar(tmp / "b", srag[::-1], gal[::-1])
        n2, s2 = ler(tmp / "b")
        confere(rc2 == 0 and n2 == n and {k: v for k, v in s2.items() if k != "sivep"} == {k: v for k, v in s.items() if k != "sivep"},
                "T10 a ordem dos arquivos na linha de comando não muda nenhum número")

        rc3, txt3 = rodar(tmp / "a", srag, gal)
        n3, _ = ler(tmp / "a")
        confere(rc3 == 0 and n3 == n and txt3.count("já estava guardado") == len(gal), "T11 lote do GAL repetido não entra de novo e os números ficam iguais")
        confere(len(list((tmp / "a" / "acumulado" / "gal").glob("*/*"))) == len(gal), "T12 pasta do acumulado guarda cada lote uma vez")

        rc4, _ = rodar(tmp / "a", srag, [])
        confere(rc4 == 0 and ler(tmp / "a")[0] == n, "T13 sem lote novo, vale o acumulado")

        (tmp / "entrada_sem").mkdir()
        sem, _ = inventar.srag(tmp / "entrada_sem", sem_coluna="CLASSI_FIN")
        rc5, txt5 = rodar(tmp / "c", sem, gal)
        confere(rc5 == 1 and "PAROU" in txt5 and "CLASSI_FIN" in txt5 and not (tmp / "c" / "saida").exists(), "T14 coluna que falta: para, diz qual e não grava saída")

        rc6, txt6 = rodar(tmp / "d", srag, gal[:1] + gal[2:])
        confere(rc6 == 1 and "sem coleta" in txt6, "T15 lote do meio faltando (dias sem coleta): para")

        rc7, txt7 = rodar(tmp / "e", srag, gal, "--ate", "2026-12-10")
        confere(rc7 == 1 and "anterior ao fim da SE" in txt7, "T16 corte antes do fim da semana do informe: para")

        import re
        saida = tmp / "a" / "saida" / "informe_30_2026-12-16"
        textos = "".join(p.read_text(encoding="utf-8") for p in saida.glob("*") if p.suffix in (".json", ".txt"))
        from openpyxl import load_workbook
        wb = load_workbook(saida / "tabelas_do_informe.xlsx", read_only=True)
        textos += " ".join(str(c) for ws in wb.worksheets for row in ws.iter_rows(values_only=True) for c in row if c is not None)
        achados = re.findall(r"INVENTADA|FICTICIA|SINTETICA|IMAGINARIA|(?<![\d.,])(?:\d{11}|\d{15}|9\d{8})(?![\d.,])", textos)
        confere(not achados, f"T17 saídas sem nome, CPF, CNS ou número de requisição (padrões achados: {len(achados)})")
        confere(bool(re.search(r"(?<![\d.,])\d{11}(?![\d.,])", "cpf 12345678901 x")) and not re.search(r"(?<![\d.,])\d{11}(?![\d.,])", "49.55653343669"),
                "T17b o padrão de CPF pega um número de 11 dígitos e não pega casas decimais")
        no_disco = sorted(q.relative_to(saida).as_posix() for q in saida.rglob("*") if q.is_file())
        confere(no_disco == sorted(rodar_informe.saidas.PREVISTOS) and len(rodar_informe.saidas.PREVISTOS) == 78
                and sorted(q.name for q in (saida / "figuras").iterdir()) == sorted(["Ceará", "Cariri", "Fortaleza", "Litoral Leste", "Norte", "Sertão Central"]),
                "T18 só os arquivos previstos na saída: números, séries (estado e regiões), tabelas auxiliares, uma planilha, registro e, em "
                "figuras/<Ceará ou região>/, seis figuras em SVG e PNG")
        rc8, _ = rodar(tmp / "f", srag, gal, "--saida", str(tmp / "fora"))
        confere(rc8 == 0 and (tmp / "fora" / "informe_30_2026-12-16" / "numeros.json").is_file() and not (tmp / "f" / "saida").exists(),
                "T19 --saida leva as saídas para outra pasta")

        # --- conferência das saídas dentro da rodada: valores plantados vêm dos arquivos inventados, lidos aqui sem o programa
        from dbfread import DBF
        from openpyxl import Workbook
        from nucleo import preparo, saidas
        reg = (saida / "registro.txt").read_text(encoding="utf-8")
        m = re.search(r"procurados (\d+) códigos .* e (\d+) nomes", reg)
        confere(bool(m) and int(m.group(1)) > 0 and int(m.group(2)) > 0,
                f"T20 o registro diz o que foi procurado nas saídas ({m.group(1) if m else '?'} códigos, {m.group(2) if m else '?'} nomes)")
        ficha = next(f for f in DBF(str(srag[0]), encoding="latin-1") if str(f["NU_CPF"] or "").strip())
        cpf, nome = str(ficha["NU_CPF"]).strip(), str(ficha["NM_PACIENT"]).strip()
        with open(gal[0], encoding="latin-1") as fh:
            cab, linha = (fh.readline().rstrip("\n").split(";") for _ in range(2))
        req = linha[cab.index("Requisição")]
        tabelas = [preparo.preparar([q], "sivep_srag", rodar_informe.SRAG_COLUNAS, rodar_informe.SRAG_PAPEIS)[0] for q in srag]
        tabelas.append(preparo.preparar(gal, "gal", rodar_informe.juncao.NEEDED, rodar_informe.juncao.NEEDED_ROLES)[0])
        codigos, nomes = saidas.identificadores(tabelas)
        entradas = {q.name for q in srag + gal}

        def plantar(rotulo: str, mexe, entradas_=entradas) -> list[str]:
            d = tmp / "plantado" / rotulo
            shutil.copytree(saida, d)
            mexe(d)
            return saidas.conferir(d, codigos, nomes, entradas_)

        def no_json(d: Path, valor) -> None:
            j = json.loads((d / "numeros.json").read_text(encoding="utf-8"))
            j["plantado"] = {"valor": valor, "lista": [valor, 2]}
            (d / "numeros.json").write_text(json.dumps(j), encoding="utf-8")

        def na_planilha(d: Path, valor) -> None:
            from openpyxl import load_workbook
            wb = load_workbook(d / "tabelas_do_informe.xlsx")
            wb.create_sheet("plantado").append(["x", valor])
            wb.save(d / "tabelas_do_informe.xlsx")

        def no_registro(d: Path, texto: str) -> None:
            with open(d / "registro.txt", "a", encoding="utf-8") as fh:
                fh.write(texto + "\n")

        confere(plantar("nada", lambda d: None) == [], "T21 cópia das saídas sem nada plantado: nenhum problema")
        pr = plantar("onze", lambda d: no_json(d, 12345678901))
        confere(len(pr) == 1 and "dígitos: 2 em numeros.json" in pr[0], "T22 número de 11 dígitos no numeros.json (valor e item de lista): pego, com a contagem")
        pr = plantar("req", lambda d: no_registro(d, f"requisição {req}."))
        confere(any("código de identificação" in x for x in pr), "T23 requisição do arquivo inventado no registro.txt: pega como código lido")
        fmt = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
        pr = plantar("cpf", lambda d: na_planilha(d, fmt))
        confere(len(pr) == 1 and "código de identificação" in pr[0], "T24 CPF do arquivo inventado, com pontos e traço, numa célula da planilha: pego como código lido")
        pr = plantar("nome", lambda d: na_planilha(d, "Paciente: " + nome.title()))
        confere(len(pr) == 1 and "nome de paciente" in pr[0], "T25 nome de paciente do arquivo inventado numa célula da planilha (minúsculas): pego")
        pr = plantar("alheio", lambda d: (d / "lista.csv").write_text("x", encoding="utf-8"))
        confere(len(pr) == 1 and "não gravou" in pr[0], "T26 arquivo a mais na pasta da rodada: pego")
        pr = plantar("decimal", lambda d: (no_json(d, 49.55653343669), no_registro(d, "percentual 31,05882352941% e 0.31058823529411766")))
        confere(pr == [], "T27 casas decimais longas (número e texto) não são acusadas")
        com_data = "SRAG_20261216.dbf"
        pr = plantar("arquivo", lambda d: no_registro(d, f"  {com_data}: 10 fichas"), entradas | {com_data})
        pr2 = plantar("arquivo2", lambda d: no_registro(d, f"  {com_data}: 10 fichas"))
        confere(pr == [] and len(pr2) == 1 and "dígitos" in pr2[0], "T28 nome de arquivo de entrada com 8 dígitos não é acusado; o mesmo texto sem ser arquivo de entrada é")
        msgs = " ".join(plantar("msg_req", lambda d: no_registro(d, req)) + plantar("msg_cpf", lambda d: na_planilha(d, cpf))
                        + plantar("msg_nome", lambda d: na_planilha(d, nome)))
        confere(bool(msgs) and all(v not in msgs for v in (req, cpf, nome)), "T29 as mensagens não repetem o valor achado")

        original = rodar_informe.planilha.gravar

        def planilha_que_vaza(destino, numeros, series, aux, figuras_png=None, regioes_png=None, sentinela_png=None):
            original(destino, numeros, series, aux, figuras_png, regioes_png, sentinela_png)
            na_planilha(destino.parent, cpf)

        rodar_informe.planilha.gravar = planilha_que_vaza
        try:
            rc9, txt9 = rodar(tmp / "g", srag, gal)
        finally:
            rodar_informe.planilha.gravar = original
        sobrou = [q.name for q in (tmp / "g" / "saida").rglob("*") if q.is_file()]
        confere(rc9 == 1 and "PAROU" in txt9 and "apagadas" in txt9 and cpf not in txt9 and not sobrou,
                f"T30 vazamento forçado numa rodada inteira (CPF na planilha): para, não mostra o valor e não sobra saída (arquivos: {len(sobrou)})")

        # --- figuras: saem, começam no zero, somam o que a tabela diz, e entram na conferência das saídas
        import struct
        import xml.etree.ElementTree as ET
        from nucleo import calculo, malha
        NS = "{http://www.w3.org/2000/svg}"
        fig = saida / "figuras" / "Ceará"
        raiz = {k: ET.fromstring((fig / f"figura_{k}.svg").read_text(encoding="utf-8")) for k in range(1, 7)}
        marcas = {k: [e for e in r.iter() if e.get("class") == "m"] for k, r in raiz.items()}
        dims_ok = True
        for k, r in raiz.items():
            cab = (fig / f"figura_{k}.png").read_bytes()[:24]
            w_png, h_png = struct.unpack(">II", cab[16:24])
            dims_ok &= cab[:8] == b"\x89PNG\r\n\x1a\n" and (w_png, h_png) == (round(int(r.get("width")) * 2.5), round(int(r.get("height")) * 2.5))
        confere(dims_ok and all(marcas.values()), "T31 as seis figuras saem em SVG e em PNG, e o PNG tem 2,5 vezes a largura e a altura do SVG")
        zero_ok = True
        for k in (1, 2, 3, 4):                                 # barras por semana: a base da pilha de cada semana é o pixel do zero
            y0 = float(raiz[k].get("data-y0"))
            base = {}
            for e in marcas[k]:
                base[e.get("data-w")] = max(base.get(e.get("data-w"), 0), float(e.get("y")) + float(e.get("height")))
            zero_ok &= bool(base) and all(abs(b - y0) < 0.01 for b in base.values())
            zero_ok &= any(e.get("data-tick") == "0" and abs(float(e.get("y")) - 4 - y0) < 0.11 for e in raiz[k].iter(NS + "text"))
        x0 = float(raiz[5].get("data-x0"))                     # idade e sexo: as duas barras partem da linha do zero
        for e in marcas[5]:
            borda = float(e.get("x")) + float(e.get("width")) if e.get("data-k") == "F" else float(e.get("x"))
            zero_ok &= abs(borda - x0) < 0.01
        confere(zero_ok, "T32 em toda figura de barras, cada barra começa no zero do eixo, e o eixo tem o rótulo 0")
        soma = lambda k, serie=None: sum(int(e.get("data-v")) for e in marcas[k] if serie is None or e.get("data-k") == serie)
        confere(soma(1, "amostras") == n["gal.amostras"]["valor"] and soma(2, "positivas") == n["gal.positivas"]["valor"]
                and soma(3) == n["srag.casos"]["valor"] and soma(5) + s["idade_fora"] == n["srag4.casos"]["valor"] and soma(6) == n["srag4.casos"]["valor"],
                "T33 os valores desenhados somam os totais da tabela (Figuras 1, 2, 3, 5 e 6)")
        confere(soma(4) == sum(sum(v.values()) for v in s["virus"].values()), "T34 a Figura 4 desenha todos os vírus identificados da série")

        def rotulos(r) -> list[int]:                           # os números deitados sobre as barras, na ordem das semanas
            return [int(e.text.replace(".", "")) for e in r.iter(NS + "text") if e.get("paint-order") == "stroke"]
        topo4 = lambda v: [sum(x.values()) for _, x in sorted(v.items(), key=lambda kv: int(kv[0]))]   # semana sem vírus: 0, como nas Figuras 1 a 3
        rot4 = {"Ceará": rotulos(raiz[4])}
        esp4 = {"Ceará": topo4(s["virus"])}
        for r, Sr in json.loads((saida / "series_regioes.json").read_text(encoding="utf-8")).items():
            rot4[r] = rotulos(ET.fromstring((saida / "figuras" / r / "figura_4.svg").read_text(encoding="utf-8")))
            esp4[r] = topo4(Sr["virus"])
        mais1 = [esp4["Ceará"][0] + 1] + esp4["Ceará"][1:]
        confere(rot4 == esp4 and len(rot4) == 6 and rot4["Ceará"] != mais1 and rot4["Ceará"],
                "T67 Figura 4 (estado e regiões): o número sobre cada barra é a soma dos vírus da semana; controle (um a mais) acusado")
        todas = sum(rodar_informe.saidas.FIGURAS_DE.values(), ())
        confere(all((saida / f).read_bytes() == (tmp / "b" / "saida" / "informe_30_2026-12-16" / f).read_bytes() for f in todas),
                "T35 duas rodadas com os mesmos arquivos (em outra ordem) dão figuras idênticas byte a byte, SVG e PNG (estado e regiões)")

        # --- figuras por região de saúde (S2, S4)
        R = json.loads((saida / "series_regioes.json").read_text(encoding="utf-8"))
        reg = calculo.regions()
        sr_of = dict(zip(reg["cod_mun_res"], reg["sr"]))
        ok_r = sorted(R) == sorted(set(reg["sr"]))
        for r, Sr in R.items():
            rz = {k: ET.fromstring((saida / "figuras" / r / f"figura_{k}.svg").read_text(encoding="utf-8")) for k in range(1, 7)}
            mk = {k: [e for e in z.iter() if e.get("class") == "m"] for k, z in rz.items()}
            sm = lambda k, serie=None: sum(int(e.get("data-v")) for e in mk[k] if serie is None or e.get("data-k") == serie)
            g = {int(w): v for w, v in Sr["gal"].items()}
            ok_r &= sm(1, "amostras") == sum(v["amostras"] for v in g.values()) and sm(2, "positivas") == sum(v["positivas"] for v in g.values())
            ok_r &= sm(3) == sum(sum(v.values()) for v in Sr["classe"].values()) and sm(4) == sum(sum(v.values()) for v in Sr["virus"].values())
            ok_r &= sm(5) == sum(sum(v.values()) for v in Sr["idade"].values()) and sm(6) == sum(Sr["mun"].values())
            ok_r &= all(int(e.get("data-v")) == g[int(e.get("data-w"))][e.get("data-k")] for e in mk[1] + mk[2])
            ok_r &= {e.get("data-w") for e in mk[6]} == {c for c, s_ in sr_of.items() if s_ == r} == set(Sr["municipios"])
            for k in (1, 2, 3, 4):
                y0 = float(rz[k].get("data-y0"))
                base = {}
                for e in mk[k]:
                    base[e.get("data-w")] = max(base.get(e.get("data-w"), 0), float(e.get("y")) + float(e.get("height")))
                ok_r &= all(abs(b - y0) < 0.01 for b in base.values())
                ok_r &= any(e.get("data-tick") == "0" and abs(float(e.get("y")) - 4 - y0) < 0.11 for e in rz[k].iter(NS + "text"))
        soma_r = {k: sum(sum(sum(v.values()) for v in Sr[k].values()) for Sr in R.values()) for k in ("classe", "virus", "idade")}
        ok_r &= soma_r["classe"] == n["srag.casos"]["valor"] and soma_r["idade"] + sum(Sr["idade_fora"] for Sr in R.values()) == n["srag4.casos"]["valor"]
        confere(ok_r, "T60 figuras de cada região: marcas = series_regioes.json, eixo no zero, mapa só com os municípios da região; regiões somam o estado")
        mexido = json.loads(json.dumps(R))
        primeira = next(iter(mexido))
        w0 = next(iter(mexido[primeira]["classe"]))
        mexido[primeira]["classe"][w0]["em_investigacao"] += 1
        try:
            calculo.check_regions(s, mexido)
            pegou = False
        except calculo.Parou as e:
            pegou = "soma das regiões" in str(e)
        confere(pegou, "T61 controle: um caso a mais numa região faz a rodada parar (a soma das regiões não dá o estado)")

        def no_svg(d: Path, texto: str) -> None:
            q = d / "figuras" / "Cariri" / "figura_3.svg"                 # numa figura de região (S5)
            q.write_text(q.read_text(encoding="utf-8").replace("</svg>", f"<text x=\"5\" y=\"5\">{texto}</text></svg>"), encoding="utf-8")

        pr = plantar("svg_cpf", lambda d: no_svg(d, fmt))
        pr2 = plantar("svg_nome", lambda d: no_svg(d, nome.title()))
        pr3 = plantar("svg_longo", lambda d: no_svg(d, "12345678"))
        confere(len(pr) == 1 and "código de identificação" in pr[0] and len(pr2) == 1 and "nome de paciente" in pr2[0] and len(pr3) == 1 and "figura_3.svg" in pr3[0],
                "T36 CPF, nome e número longo plantados num SVG: pegos")
        pr = plantar("png", lambda d: (d / "figuras" / "Ceará" / "figura_1.png").write_text("isto não é uma imagem", encoding="utf-8"))
        confere(len(pr) == 1 and "não abre" in pr[0], "T37 arquivo .png que não é imagem: pego")

        original_topo = malha.TOPO
        mexida = tmp / "malha_mexida.json"
        mexida.write_bytes(original_topo.read_bytes() + b" ")
        malha.TOPO = mexida
        try:
            rc10, txt10 = rodar(tmp / "h", srag, gal)
        finally:
            malha.TOPO = original_topo
        confere(rc10 == 1 and "PAROU" in txt10 and "malha" in txt10 and not [q for q in (tmp / "h" / "saida").rglob("*") if q.is_file()],
                "T38 arquivo da malha alterado: para e não deixa saída")

        # --- tabelas auxiliares e sentinela
        aux0 = json.loads((saida / "tabelas_auxiliares.json").read_text(encoding="utf-8"))
        T0 = aux0["tabelas"]
        confere("sem exportação da sentinela" in txt and "sem exportações de SRAG de anos anteriores" in txt and T0["sentinela"] is None
                and aux0["sentinela_unidades"] is None and list(T0["anos"]) == ["2025", "2026"],
                "T39 rodada sem --sentinela e sem --srag-anteriores: sai, o registro diz o que faltou e a tabela por ano só tem 2025 e 2026")
        confere(aux0["numeros"]["janela.atual"]["valor"] == n["srag4.casos"]["valor"] == sum(m["casos4"] for m in T0["municipios"])
                and T0["gravidade_total"]["casos"] == n["srag.casos"]["valor"] == sum(m["casos_periodo"] for m in T0["municipios"])
                and sum(r["amostras"] for r in T0["gal_idade"]) == T0["gal_total"]["amostras"] == sum(s["gal"][str(w)]["amostras"] for w in s["last4"])
                and sum(sum(v.values()) for v in T0["anos"].values()) >= n["srag.casos"]["valor"],
                "T40 tabelas auxiliares fecham com os números do informe (janela atual, municípios, gravidade, amostras do GAL)")
        ant, ea = inventar.srag_anterior(ent, es["_cabecalho"], es["_ficha_de_2026"])
        sg, esg = inventar.sentinela(ent)
        rc11, txt11 = rodar(tmp / "i", srag, gal, "--srag-anteriores", str(ant), "--sentinela", str(sg))
        d11 = tmp / "i" / "saida" / "informe_30_2026-12-16"
        confere(rc11 == 0, "T41 rodada com exportação de ano anterior e sentinela termina sem parar")
        if rc11:
            print(txt11)
            return 1
        aux = json.loads((d11 / "tabelas_auxiliares.json").read_text(encoding="utf-8"))
        T = aux["tabelas"]
        n11 = json.loads((d11 / "numeros.json").read_text(encoding="utf-8"))
        confere(n11 == n and sum(T["anos"]["2024"].values()) == ea["2024"] and T["anos"]["2025"] == T0["anos"]["2025"] and T["anos"]["2026"] == T0["anos"]["2026"],
                f"T42 ano anterior: {ea['2024']} casos de 2024 na tabela por ano; ficha repetida na exportação nova e ficha de 2025 no arquivo antigo não contam; os 93 números não mudam")
        sem = T["sentinela"]["semanas"]
        tot = {k: sum(w[k] for w in sem.values()) for k in ("fichas", "analisadas", "positivas", "flu_a")}
        confere(tot == {k: esg[k] for k in tot} and T["sentinela"]["unidades"] == 3 and esg["fora_nao_sentinela"] == 10 and esg["digitadas_depois"] == 5,
                f"T43 sentinela: {esg['fichas']} fichas, {esg['analisadas']} analisadas, {esg['positivas']} positivas; unidade não sentinela e digitadas depois do corte ficam fora")
        U = {u["unidade"]: sum(w["fichas"] for w in u["semanas"].values()) for u in aux["sentinela_unidades"]}
        confere(U == {"Fortaleza A": esg["por_unidade"]["1111111"], "Fortaleza B": esg["por_unidade"]["2222222"], "Sobral": esg["por_unidade"]["3333333"]}
                and sum(U.values()) == esg["fichas"],
                "T44 sentinela por unidade: município e letra pela ordem do código entre as unidades com ficha no ano (a de Sobral só com fichas de 2025 não toma letra, D140); soma = total")
        from openpyxl import load_workbook
        wb = load_workbook(d11 / "tabelas_do_informe.xlsx", read_only=True)
        celulas = " ".join(str(c) for ws in wb.worksheets for linha in ws.iter_rows(values_only=True) for c in linha if c is not None)
        abas = [ws.title for ws in wb.worksheets]
        wb.close()
        tudo11 = celulas + (d11 / "tabelas_auxiliares.json").read_text(encoding="utf-8") + (d11 / "registro.txt").read_text(encoding="utf-8")
        import re
        soltos = set(re.findall(r"(?<![\d.,])\d+(?![\d])", tudo11))      # números inteiros como aparecem; casa decimal (33,3333333) não é código
        confere(not any(u in soltos for u in inventar.UNIDADES) and "49" in soltos and "Sentinela por unidade" in abas and "Casos por ano" in abas,
                "T45 nenhum código de unidade nas tabelas auxiliares, na planilha nem no registro")

        def unidade_na_planilha(d: Path) -> None:
            wb = load_workbook(d / "tabelas_do_informe.xlsx")
            wb["Sentinela por unidade"]["A2"] = "unidade 1111111"
            wb.save(d / "tabelas_do_informe.xlsx")

        dp = tmp / "plantado" / "unidade"
        shutil.copytree(d11, dp)
        limpo = saidas.conferir(dp, set(), set(), {q.name for q in srag + gal + [ant, sg]}, frozenset(), set(inventar.UNIDADES), True)
        sem_flag = saidas.conferir(dp, set(), set(), {q.name for q in srag + gal + [ant, sg]}, frozenset(), set(inventar.UNIDADES))
        confere(sorted(q.name for q in (d11 / "figuras" / "Sentinela").iterdir()) == sorted(f.split("/")[-1] for f in saidas.FIGURAS_SENTINELA)
                and not (saida / "figuras" / "Sentinela").exists() and len(sem_flag) == 1 and "não gravou" in sem_flag[0],
                "T63 figuras da sentinela: 6 arquivos em figuras/Sentinela só na rodada com sentinela; sem o aviso de sentinela, a conferência acusa a pasta (controle)")
        unidade_na_planilha(dp)
        pr = saidas.conferir(dp, set(), set(), {q.name for q in srag + gal + [ant, sg]}, frozenset(), set(inventar.UNIDADES), True)
        confere(limpo == [] and len(pr) == 1 and "unidade sentinela" in pr[0] and "1111111" not in pr[0], "T46 código de unidade plantado na planilha: pego, sem repetir o código")
        ruim, _ = inventar.sentinela(ent, codigo_ruim=True)
        rc12, txt12 = rodar(tmp / "j", srag, gal, "--sentinela", str(ruim))
        confere(rc12 == 1 and "PAROU" in txt12 and "PCR_RESUL" in txt12 and not [q for q in (tmp / "j" / "saida").rglob("*") if q.is_file()],
                "T47 sentinela com código fora do dicionário: para, diz a coluna e não deixa saída")
        # ---- texto das saídas sem nome interno (R2) e modo de arrastar (L1 a L4)
        import arrastar
        import datetime as dt
        textos = "".join((d11 / f).read_text(encoding="utf-8") for f in ("numeros.json", "series.json", "tabelas_auxiliares.json", "registro.txt"))
        textos += "".join(q.read_text(encoding="utf-8") for q in sorted((d11 / "figuras").rglob("*.svg"))) + celulas
        wb = load_workbook(d11 / "tabelas_do_informe.xlsx")
        alvos = [c.hyperlink.location for c in wb["Sumário"]["A"] if c.hyperlink]
        nomes_alvo = [a.split("!")[0].strip("'#") for a in alvos]
        volta = all(ws["A3"].hyperlink is not None and ws["A3"].hyperlink.location == "'Sumário'!A1" for ws in wb.worksheets[1:])
        confere(wb.sheetnames[0] == "Sumário" and sorted(nomes_alvo) == sorted(wb.sheetnames[1:]) and volta,
                f"T54 planilha: sumário na primeira aba com um link para cada uma das outras {len(wb.sheetnames) - 1} abas, e cada aba com link de volta")
        sem_cinza = [ws.title for ws in wb.worksheets if ws.title.startswith(("Fig 1", "Fig 3", "Fig 4", "Óbitos por semana"))
                     and not any(c.fill.fgColor.rgb in ("00E7E6E6", "FFE7E6E6") for row in ws.iter_rows(min_row=7) for c in row[:1])]
        confere(not sem_cinza, f"T55 planilha: as quatro últimas semanas em cinza nas abas por semana (sem cinza: {sem_cinza})")
        f4 = [[c for c in r] for r in wb["Fig 4 SRAG vírus"].iter_rows(min_row=5, values_only=True) if r[0] and (str(r[0]).startswith("SE ") or r[0] == "Total")]
        cvs = json.loads((d11 / "tabelas_auxiliares.json").read_text(encoding="utf-8"))["tabelas"]["com_virus_semana"]
        n11, s11 = (json.loads((d11 / f"{x}.json").read_text(encoding="utf-8")) for x in ("numeros", "series"))
        confere(len(f4) == len(s11["weeks"]) + 1 and f4[-1][1:3] == [n11["srag.casos"]["valor"], n11["srag.com_virus"]["valor"]]
                and sum(cvs[str(w)] for w in s11["last4"]) == n11["srag4.com_virus"]["valor"] and sum(r[4] for r in f4[:-1]) == f4[-1][4]
                and all(r[4] == sum(r[5::2]) and max(r[5::2]) <= r[2] <= r[1] for r in f4),
                "T68 planilha, aba da Figura 4: casos e casos com algum vírus fecham com os números do informe; vírus identificados = soma dos sete")
        ORDEM = ["Sumário", "Fig 1 GAL positividade", "Fig 2 GAL entre positivas", "GAL nas três janelas", "GAL 4 sem por idade", "GAL 4 sem por região",
                 "Fig 3 SRAG classificação", "SRAG classificação 4 sem", "Fig 4 SRAG vírus", "SRAG vírus 4 sem", "Fig 5 Idade e sexo",
                 "Fig 6 Municípios 4 sem", "SRAG vírus por idade", "Casos por ano", "Atraso de digitação", "Janelas por região",
                 "Gravidade por classificação", "Gravidade por idade", "Óbitos por semana", "Óbitos 4 sem", "Óbitos por idade",
                 "Sentinela por semana", "Sentinela, resumo por unidade", "Sentinela por unidade", "Números do texto", "Municípios", "Como foi calculado",
                 "Região Cariri", "Região Fortaleza", "Região Litoral Leste", "Região Norte", "Região Sertão Central"]
        secoes = [c.value for c in wb["Sumário"]["A"] if c.value and str(c.value)[:2] in ("1.", "2.", "3.", "4.", "5.", "6.")]
        confere(wb.sheetnames == ORDEM and len(secoes) == 6, f"T56 planilha: abas na ordem do informe e sumário em {len(secoes)} seções")

        def imagens_por_aba(xlsx: Path) -> dict[str, list[bytes]]:
            import posixpath
            import xml.etree.ElementTree as ET
            import zipfile
            R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
            z = zipfile.ZipFile(xlsx)

            def rels(parte: str) -> dict[str, str]:
                d, f = posixpath.split(parte)
                nome = posixpath.join(d, "_rels", f + ".rels")
                if nome not in z.namelist():
                    return {}
                alvo = lambda g: g[1:] if g.startswith("/") else posixpath.normpath(posixpath.join(d, g))      # alvo absoluto ou relativo
                return {r.get("Id"): alvo(r.get("Target")) for r in ET.fromstring(z.read(nome))}
            wr = rels("xl/workbook.xml")
            out = {}
            for s in ET.fromstring(z.read("xl/workbook.xml")).iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheet"):
                folha = wr[s.get(R + "id")]
                out[s.get("name")] = [z.read(img) for dr in rels(folha).values() if "drawing" in dr for img in rels(dr).values()]
            return out
        figs = imagens_por_aba(d11 / "tabelas_do_informe.xlsx")
        ok_fig = all(figs[n] == [(d11 / "figuras" / "Ceará" / f"figura_{i}.png").read_bytes()] for i, n in enumerate(ORDEM[1:3] + [ORDEM[6], ORDEM[8], ORDEM[10], ORDEM[11]], 1))
        from nucleo import planilha as pl
        ok_graf = []
        for nome, lista, cores, eixo in (("SRAG classificação 4 sem", pl.CLASSE, pl.COR_CLASSE, "Casos de SRAG"),
                                         ("SRAG vírus 4 sem", pl.VIRUS_SRAG, pl.COR_VIRUS, "Casos de SRAG com o vírus"),
                                         ("Óbitos 4 sem", pl.CLASSE, pl.COR_CLASSE, "Óbitos por SRAG")):
            linhas = {r[0]: r[1:3] for r in wb[nome].iter_rows(min_row=6, values_only=True) if r[0] and isinstance(r[1], int)}
            itens = [(k, n, cores[k], linhas[n][0], 100 * linhas[n][1] if linhas[n][1] is not None else None) for k, n in lista]
            ok_graf.append(figs[nome] == [pl.grafico(itens, eixo)])
        semimg = [n for n in ORDEM[:27] if n not in ("Sentinela por semana", "Sentinela, resumo por unidade") and n not in (ORDEM[1:3] + [ORDEM[6], ORDEM[7], ORDEM[8], ORDEM[9], ORDEM[10], ORDEM[11], ORDEM[19]]) and figs.get(n)]
        regs = {n[len("Região "):]: sorted(figs[n]) == sorted((d11 / "figuras" / n[len("Região "):] / f"figura_{i}.png").read_bytes() for i in range(1, 7))
                for n in ORDEM[27:]}
        confere(all(regs.values()) and len(regs) == 5, "T62 planilha: uma aba por região, no fim, com as seis figuras idênticas às da pasta da região")
        fs = lambda n: (d11 / "figuras" / "Sentinela" / f"{n}.png").read_bytes()
        confere(figs["Sentinela por semana"] == [fs("semanas")] and sorted(figs["Sentinela, resumo por unidade"]) == sorted([fs("calendario"), fs("mapa")]),
                "T64 planilha: gráfico semanal, calendário e mapa da sentinela nas abas da seção 4, idênticos aos PNG da pasta")
        # figura = tabela (V3): cada marca das três figuras contra o tabelas_auxiliares.json, e controle com um valor trocado
        def marcas_sentinela(pasta: Path, A: dict) -> int:
            erros = 0
            sem_ = {int(k): v for k, v in A["tabelas"]["sentinela"]["semanas"].items()}
            esp = {("positivas", w): r["positivas"] for w, r in sem_.items()} | {("negativas", w): r["analisadas"] - r["positivas"] for w, r in sem_.items()} \
                | {("sem_resultado", w): r["fichas"] - r["analisadas"] for w, r in sem_.items()}
            got = {(k, int(w)): int(v) for k, w, v in re.findall(r'class="m" data-k="(\w+)" data-w="(\d+)" data-v="(\d+)"', (pasta / "semanas.svg").read_text(encoding="utf-8"))}
            erros += sum(got.get(key, 0) != v for key, v in esp.items()) + len(set(got) - set(esp))
            esp = {(u["unidade"], int(w), k): r[k] for u in A["sentinela_unidades"] for w, r in u["semanas"].items() for k in ("flu_a", "flu_b", "sars2", "vsr", "rino", "adeno", "mpv", "outro") if r[k] and r["analisadas"]}
            got = {(u, int(w), k): int(v) for u, w, k, v in re.findall(r'class="m" data-w="([^"]+)" data-s="(\d+)" data-k="(\w+)" data-v="(\d+)"', (pasta / "calendario.svg").read_text(encoding="utf-8"))}
            erros += sum(got.get(key) != v for key, v in esp.items()) + len(set(got) - set(esp))
            mp = (pasta / "mapa.svg").read_text(encoding="utf-8")
            from nucleo.figuras_sentinela import periodos
            per = periodos(int(A["tabelas"]["sentinela"]["semanas"] and max(int(k) for k in A["tabelas"]["sentinela"]["semanas"]) % 100))
            blocos = re.findall(r'<g class="u" data-w="([^"]+)" data-n="(\d+)" data-t="(\d+)"', mp)
            esp = [(u["unidade"], str(sum(sum(r[k] for k in ("flu_a", "flu_b", "sars2", "vsr", "rino", "adeno", "mpv", "outro")) for w, r in u["semanas"].items() if int(w) in ws)),
                    str(sum(r["analisadas"] for w, r in u["semanas"].items() if int(w) in ws))) for _, ws in per for u in A["sentinela_unidades"]]
            return erros + sum(a != b for a, b in zip(blocos, esp)) + abs(len(blocos) - len(esp))
        pasta_sg = d11 / "figuras" / "Sentinela"
        A2 = json.loads(json.dumps(aux))
        A2["sentinela_unidades"][0]["semanas"][next(iter(A2["sentinela_unidades"][0]["semanas"]))]["fichas"] += 1
        w0 = next(iter(A2["tabelas"]["sentinela"]["semanas"]))
        A2["tabelas"]["sentinela"]["semanas"][w0]["positivas"] += 1
        A3 = json.loads(json.dumps(aux))
        u0 = A3["sentinela_unidades"][0]
        wpos = next(w for w, r in u0["semanas"].items() if r["analisadas"] and any(r[k] for k in ("flu_a", "flu_b", "sars2", "rino")))
        kpos = next(k for k in ("flu_a", "flu_b", "sars2", "rino") if u0["semanas"][wpos][k])
        u0["semanas"][wpos][kpos] += 1
        e0, e2, e3 = marcas_sentinela(pasta_sg, aux), marcas_sentinela(pasta_sg, A2), marcas_sentinela(pasta_sg, A3)
        confere(e0 == 0 and e2 > 0 and e3 > 0, f"T65 figuras da sentinela = tabela: 0 diferença; controles (positivas de uma semana +1: {e2}; um vírus de uma unidade +1: {e3}) acusados")
        rings = [tuple(map(float, x)) for x in re.findall(r'data-cx="([\d.]+)" data-cy="([\d.]+)" data-r="([\d.]+)"', (pasta_sg / "mapa.svg").read_text(encoding="utf-8"))]
        nu = len(aux["sentinela_unidades"])
        sobrepoe = sum(1 for p0 in range(0, len(rings), nu) for i in range(p0, p0 + nu) for j in range(i + 1, p0 + nu)
                       if ((rings[i][0] - rings[j][0]) ** 2 + (rings[i][1] - rings[j][1]) ** 2) ** .5 < rings[i][2] + rings[j][2])
        confere(len(rings) == 4 * nu and sobrepoe == 0, f"T66 mapa da sentinela: {len(rings)} roscas (4 trimestres × {nu} unidades), nenhuma sobreposta a outra no mesmo trimestre")
        confere(ok_fig and all(ok_graf) and not semimg,
                "T57 planilha: abas Fig 1 a 6 com a figura da rodada (PNG idêntico ao figura_N.png); abas das quatro semanas com o gráfico refeito da própria tabela; nenhuma imagem nas outras")
        from nucleo import figuras as fg
        sv = fg.barras([("a", "A", "#000", 7, 50.0), ("b", "B", "#000", 0, 0.0), ("c", "C", "#000", 12, None)], "x")
        x0 = float(re.search(r'data-x0="([\d.]+)"', sv).group(1))
        barras_ = re.findall(r'data-k="(\w)" data-v="(\d+)" x="([\d.]+)" y="[\d.]+" width="([\d.]+)"', sv)
        pw, xm = float(re.search(r'data-pw="([\d.]+)"', sv).group(1)), int(re.search(r'data-xmax="(\d+)"', sv).group(1))
        confere([(k, int(v)) for k, v, *_ in barras_] == [("a", 7), ("c", 12)] and all(abs(float(x) - x0) < 1e-6 and abs(float(w) - pw * int(v) / xm) < 1e-2
                for _, v, x, w in barras_) and 'data-tick="0"' in sv,
                "T58 gráfico de barras: cada barra começa no zero do eixo e tem o comprimento do valor; zero não desenha barra")
        ordem = []
        for nome, lista, cores in (("SRAG classificação 4 sem", pl.CLASSE, pl.COR_CLASSE), ("SRAG vírus 4 sem", pl.VIRUS_SRAG, pl.COR_VIRUS),
                                   ("Óbitos 4 sem", pl.CLASSE, pl.COR_CLASSE)):
            linhas = {r[0]: r[1] for r in wb[nome].iter_rows(min_row=6, values_only=True) if r[0] and isinstance(r[1], int)}
            sv = fg.barras([(k, n, cores[k], linhas[n], None) for k, n in lista], "x", ordenar=True)
            ks = re.findall(r'<text[^>]*>([^<]+)</text>', sv)
            nomes_ = [n for n in ks if n in dict(lista).values()]
            vals = [linhas[n] for n in nomes_]
            pos = [[k for k, n in lista].index(dict((n, k) for k, n in lista)[x]) for x in nomes_]
            ok = len(nomes_) == len(lista) and all(vals[i] > vals[i + 1] or (vals[i] == vals[i + 1] and pos[i] < pos[i + 1]) for i in range(len(vals) - 1))
            cor_ok = all(re.search(rf'data-k="{k}" data-v="\d+"[^>]*fill="{re.escape(cores[k])}"', sv) for k, _ in lista if linhas[dict(lista)[k]])
            ordem.append(ok and cor_ok)
        confere(all(ordem), "T59 gráficos das quatro semanas: do maior para o menor (empate na ordem das figuras), cada barra com a cor da figura")
        wb.close()
        internos = re.findall(r"\be\d+\.|\b[ED]\d{1,3}\b|\b[a-z]\d{2}[a-z]?_[a-z]|casos_b|\"est\"", textos)
        n11 = json.loads((d11 / "numeros.json").read_text(encoding="utf-8"))
        confere(not internos and "descrita no LEIA-ME" in n11["srag.casos"]["regra"] and len(re.findall(r"\bE1\b", 'regra E1 "est"')) == 1,
                f"T48 nenhum nome interno nas saídas (código de trabalho, nome de script): {len(internos)} ocorrência(s)")

        HOJE = dt.date(2026, 12, 16)

        def arrastado(pasta: Path, arquivos: list[Path], respostas: list[str]) -> tuple[int, str]:
            fila = iter(respostas)

            def entrada(texto):
                print(texto, end="")
                return next(fila)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = arrastar.main([str(q) for q in arquivos], entrada=entrada, hoje=HOJE, pasta=pasta)
            return rc, out.getvalue()

        todos = [sg, gal[1], srag[1], ant, gal[0], srag[0]] + gal[2:]          # fora de ordem
        rc13, txt13 = arrastado(tmp / "k", todos, ["30", "49", "", "15/12/2026", "s"])
        dk = tmp / "k" / "saida" / "informe_30_2026-12-16"
        iguais = rc13 == 0 and all((dk / f).read_bytes() == (d11 / f).read_bytes() for f in saidas.PREVISTOS if not f.endswith((".xlsx", ".png", "registro.txt")))
        confere(iguais and "RESULTADO: OK" in txt13 and f"SRAG de anos anteriores (só tabelas auxiliares): {ant.name} (2024)" in txt13
                and "SE 49 de 2026 (06/12/2026 a 12/12/2026)" in txt13,
                "T49 arquivos arrastados fora de ordem: cada um reconhecido pelo conteúdo; números, séries, tabelas e desenhos iguais aos da linha de comando")
        estranho = ent / "anotacoes.txt"
        estranho.write_text("nada", encoding="utf-8")
        rc14, txt14 = arrastado(tmp / "l", todos + [estranho], ["30", "49/2026", "", "", "s"])
        rc15, txt15 = arrastado(tmp / "m", [srag[1]] + gal, ["30", "49", "", "", "s"])
        confere(rc14 == 1 and "PAROU: não reconheci anotacoes.txt" in txt14 and not (tmp / "l").exists()
                and rc15 == 1 and "faltou a exportação de SRAG hospitalizado de 2025" in txt15 and not (tmp / "m").exists(),
                "T50 arquivo que não é do SIVEP-Gripe nem do GAL, ou falta do SRAG de um dos dois anos: para e diz qual, sem gravar nada")
        rc16, txt16 = arrastado(tmp / "n", todos, ["trinta", "30", "60", "50", "49", "31/02/2026", "10/12/2026", "", "15/12/2026", "s"])
        dn = tmp / "n" / "saida" / "informe_30_2026-12-16"
        confere(rc16 == 0 and txt16.count("Não entendi") == 5 and "ainda não terminou" in txt16 and "SE 49 de 2026" in txt16 and "de 2025 (" not in txt16 and "anterior ao fim da semana" in txt16
                and json.loads((dn / "series.json").read_text(encoding="utf-8"))["ate"] == "2026-12-16",
                "T51 respostas inválidas (texto, semana 60, semana que não terminou, data impossível, corte antes do fim da semana): pergunta de novo; Enter usa o padrão")
        rc20, txt20 = arrastado(tmp / "r", todos, ["30", "49", "", "", "s"])
        confere(rc20 == 1 and "antes da data de corte do GAL pedida (16/12/2026)" in txt20 and "até 15/12/2026" in txt20 and "RESULTADO: PAROU" in txt20
                and not [q for q in (tmp / "r" / "saida").rglob("*") if q.is_file()],
                "T53 corte do GAL depois do último resultado liberado nos lotes: para, diz a data a usar e não deixa saída")
        rc17, txt17 = arrastado(tmp / "o", todos, ["30", "49", "", "", "x", "n"])
        rc18, txt18 = arrastado(tmp / "p", todos, ["0", "-1", "abc"])
        rc19, txt19 = arrastado(tmp / "q", [], [])
        confere(rc17 == 1 and "Encerrado sem gravar nada" in txt17 and not (tmp / "o").exists() and rc18 == 1 and "3 respostas inválidas" in txt18
                and rc19 == 1 and "Nenhum arquivo recebido" in txt19,
                "T52 resposta N na confirmação, três respostas inválidas seguidas ou nenhum arquivo: encerra sem gravar nada")
    print(f"\n{len(FALHAS)} falha(s)")
    return 1 if FALHAS else 0


if __name__ == "__main__":
    sys.exit(main())
