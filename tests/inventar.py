"""Arquivos INVENTADOS para os testes: duas exportações de SRAG (.dbf) e lotes do GAL (.csv), com os nomes de coluna das
exportações reais e nenhum dado de pessoa real. Devolve também as contagens esperadas, anotadas enquanto as linhas são
criadas (não calculadas pelo programa).

Semanas usadas (domingo a sábado): SE 49/2025 começa em 30/11/2025; SE 53/2025 vai de 28/12/2025 a 03/01/2026;
SE 46/2026 começa em 15/11/2026; SE 49/2026 vai de 06/12 a 12/12/2026.
"""
import datetime as dt
import random
import struct
import tomllib
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SPEC = AQUI.parent / "app" / "nucleo" / "spec"
D = dt.date
INICIO, FIM = D(2025, 11, 30), D(2026, 12, 12)          # janela do informe nº 30: SE 49/2025 a SE 49/2026
QUATRO = D(2026, 11, 15)                                 # primeiro dia das quatro últimas semanas
MUNICIPIOS = ["230440", "230730", "231290", "230765", "230370", "230160", "230190", "230260", "230420", "230840", "230010", "230020"]
NOMES = ["ANA", "BEATRIZ", "CARLA", "DANIEL", "EDUARDO", "FABIO", "GABRIELA", "HELENA", "IGOR", "JOANA", "LUCAS", "MARIA"]
SOBRENOMES = ["INVENTADA", "FICTICIA", "TESTE", "EXEMPLO", "SINTETICA", "IMAGINARIA", "MODELO", "ENSAIO"]


def gera_cpf(r: random.Random) -> str:
    while True:
        d = "".join(str(r.randint(0, 9)) for _ in range(9))
        for n in (9, 10):
            d += str((sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10) % 11 % 10)
        if len(set(d)) > 1:
            return d


def gera_cns(r: random.Random) -> str:
    while True:
        base = str(r.choice([7, 8, 9])) + "".join(str(r.randint(0, 9)) for _ in range(13))
        dv = (11 - sum(int(c) * (15 - i) for i, c in enumerate(base)) % 11) % 11
        if dv < 10:
            return base + str(dv)


def escrever_dbf(path: Path, cab: list[str], linhas: list[list], enc: str = "latin-1") -> None:
    vals = [["" if v is None else str(v) for v in l] for l in linhas]
    larg = [min(254, max([1] + [len(r[i].encode(enc)) for r in vals])) for i in range(len(cab))]
    hoje = dt.date.today()
    b = bytearray(struct.pack("<BBBBIHH20x", 0x03, hoje.year - 1900, hoje.month, hoje.day, len(vals), 32 + 32 * len(cab) + 1, 1 + sum(larg)))
    for nome, w in zip(cab, larg):
        b += struct.pack("<11sc4xBB14x", nome.encode("ascii")[:10].ljust(11, b"\x00"), b"C", w, 0)
    b += b"\x0d"
    for r in vals:
        b += b" " + b"".join(v.encode(enc)[:w].ljust(w, b" ") for v, w in zip(r, larg))
    path.write_bytes(bytes(b + b"\x1a"))


def pessoa(r: random.Random, i: int) -> dict:
    nasc = D(1935, 1, 1) + dt.timedelta(days=r.randint(0, 33000))
    return {"NU_CPF": gera_cpf(r) if i % 4 else None, "NU_CNS": gera_cns(r) if i % 3 == 0 else None,
            "NM_PACIENT": f"{r.choice(NOMES)} {r.choice(SOBRENOMES)} {r.choice(SOBRENOMES)} {i}", "DT_NASC": nasc, "CS_SEXO": r.choice("MF"),
            "NM_MAE_PAC": f"{r.choice(NOMES)} {r.choice(SOBRENOMES)} MAE {i}"}


def srag(pasta: Path, semente: int = 7, sem_coluna: str | None = None) -> tuple[list[Path], dict]:
    """Duas exportações (2025 e 2026). Esperado: casos de residentes na janela e nas quatro semanas, sem as segundas fichas."""
    r = random.Random(semente)
    manter = [c for c in tomllib.loads((SPEC / "sivep_srag.toml").read_text(encoding="utf-8"))["manter"] if c != "VG_CODDEST"]
    cab = ["NU_NOTIFIC", "NU_CPF", "NU_CNS", "NM_PACIENT", "DT_NASC", "NM_MAE_PAC", "NU_DO", "REQUI_GAL"] + manter
    cab = [c for c in dict.fromkeys(cab) if c != sem_coluna]
    f = lambda d: d.strftime("%d/%m/%Y")
    linhas, esp, n = {2025: [], 2026: []}, {"periodo": 0, "quatro": 0, "segundas_fichas": 0, "fora_do_ce": 0, "digitadas_depois": 0}, 0

    def ficha(p: dict, sin: dt.date, ce: bool = True, dig: dt.date | None = None) -> None:
        nonlocal n
        n += 1
        row = {c: r.choice(["1", "2", "9", None]) for c in manter}
        row.update(p)
        row.update({"NU_NOTIFIC": f"3{n:09d}", "NU_DO": None, "REQUI_GAL": None, "DT_NASC": f(p["DT_NASC"]), "DT_SIN_PRI": f(sin),
                    "DT_NOTIFIC": f(sin + dt.timedelta(days=2)), "DT_DIGITA": f(dig or sin + dt.timedelta(days=3)), "SEM_PRI": None, "SEM_NOT": None,
                    "SG_UF": "CE" if ce else "PE", "CO_MUN_RES": r.choice(MUNICIPIOS) if ce else "261160", "CO_MUN_NOT": "230440",
                    "NU_IDADE_N": None, "TP_IDADE": None, "CLASSI_FIN": r.choice(["1", "2", "3", "4", "5", None, None]),
                    "TP_FLU_PCR": r.choice(["1", "2", None, None]), "PCR_RINO": r.choice(["1", None, None]), "PCR_VSR": r.choice(["1", None, None, None])})
        linhas[sin.year].append([row.get(c) for c in cab])

    dias = (FIM - INICIO).days
    for i in range(900):                                    # uma ficha por pessoa, dentro da janela
        sin = INICIO + dt.timedelta(days=r.randint(0, dias))
        ficha(pessoa(r, i), sin)
        esp["periodo"] += 1
        esp["quatro"] += sin >= QUATRO
    for i in range(900, 940):                               # mesma pessoa (CPF), segunda ficha 10 dias depois: não conta
        p = pessoa(r, 1)
        sin = D(2026, 3, 1) + dt.timedelta(days=i - 900)
        ficha(p, sin)
        ficha(p, sin + dt.timedelta(days=10))
        esp["periodo"] += 1
        esp["segundas_fichas"] += 1
    for i in range(940, 960):                               # mesma pessoa, segunda ficha 60 dias depois: conta
        p = pessoa(r, 1)
        sin = D(2026, 5, 1) + dt.timedelta(days=i - 940)
        ficha(p, sin)
        ficha(p, sin + dt.timedelta(days=60))
        esp["periodo"] += 2
    for i in range(960, 990):                               # residente de outro estado nas quatro semanas: não conta
        ficha(pessoa(r, i), QUATRO + dt.timedelta(days=i % 20), ce=False)
        esp["fora_do_ce"] += 1
    for i in range(990, 1000):                              # digitada depois do corte de 16/12/2026: não conta
        ficha(pessoa(r, i), D(2026, 12, 8), dig=D(2026, 12, 17))
        esp["digitadas_depois"] += 1
    for i in range(1000, 1030):                             # antes da janela: não conta
        ficha(pessoa(r, i), D(2025, 11, 1))
    arquivos = []
    for ano in (2025, 2026):
        p = pasta / f"SRAGHOSPITALIZADO_INVENTADO_{ano}.dbf"
        escrever_dbf(p, cab, linhas[ano])
        arquivos.append(p)
    esp["_cabecalho"], esp["_ficha_de_2026"] = cab, linhas[2026][0]
    return arquivos, esp


def srag_anterior(pasta: Path, cab: list[str], repetida: list, semente: int = 17, ano: int = 2024, prefixo: str = "4") -> tuple[Path, dict]:
    """Exportação de um ano anterior (2024, se nada for dito). Esperado na tabela de casos por ano: só as fichas de residentes com sintomas em 2024; a ficha de
    2025 que veio neste arquivo e a ficha que também está na exportação nova não entram por aqui."""
    r = random.Random(semente)
    f = lambda d: d.strftime("%d/%m/%Y")
    linhas, esp = [], {str(ano): 0}
    for i in range(120):
        sin = D(ano, 2, 4) + dt.timedelta(days=r.randint(0, 300)) if i < 119 else D(2025, 3, 10)
        ce = i % 10 != 0
        row = {c: r.choice(["1", "2", "9", None]) for c in cab}
        row.update(pessoa(r, 5000 + i))
        row.update({"NU_NOTIFIC": f"{prefixo}{i:09d}", "NU_DO": None, "REQUI_GAL": None, "DT_NASC": f(row["DT_NASC"]), "DT_SIN_PRI": f(sin),
                    "DT_NOTIFIC": f(sin + dt.timedelta(days=2)), "DT_DIGITA": f(sin + dt.timedelta(days=3)), "DT_EVOLUCA": None, "SEM_PRI": None,
                    "SEM_NOT": None, "SG_UF": "CE" if ce else "PE", "CO_MUN_RES": r.choice(MUNICIPIOS) if ce else "261160", "CO_MUN_NOT": "230440",
                    "NU_IDADE_N": None, "TP_IDADE": None, "CLASSI_FIN": "4"})
        linhas.append([row.get(c) for c in cab])
        esp[str(ano)] += ce and sin.year == ano
    linhas.append(list(repetida))
    p = pasta / f"SRAGHOSPITALIZADO_INVENTADO_{ano}.dbf"
    escrever_dbf(p, cab, linhas)
    return p, esp


UNIDADES = {"1111111": "230440", "2222222": "230440", "3333333": "231290", "0999999": "231290", "2563746": "230440"}   # a última não é sentinela


def sentinela(pasta: Path, semente: int = 13, codigo_ruim: bool = False) -> tuple[Path, dict]:
    """Fichas de síndrome gripal inventadas: duas unidades em Fortaleza, uma em Sobral com fichas em 2026, outra em Sobral só
    com fichas de 2025 (código menor; sem ficha no ano, não toma letra, D140), e uma unidade que não é sentinela. Esperado: contagens de 2026."""
    r = random.Random(semente)
    manter = tomllib.loads((SPEC / "sivep_sg.toml").read_text(encoding="utf-8"))["manter"]
    cab = list(dict.fromkeys(["NUM_REGIST", "NU_CPF", "NU_CNS", "NOME_PAC", "DT_NASC", "REQUI_GAL"] + manter))
    f = lambda d: d.strftime("%d/%m/%Y")
    linhas = []
    esp = {"fichas": 0, "analisadas": 0, "positivas": 0, "flu_a": 0, "por_unidade": {}, "fora_nao_sentinela": 0, "digitadas_depois": 0}

    def ficha(i: int, unid: str, sin: dt.date, dig: dt.date | None = None) -> None:
        p = pessoa(r, 7000 + i)
        res = r.choice(["1", "1", "2", "2", "5", None])
        flu = r.choice(["1", "2", None]) if res == "1" else None
        row = {c: None for c in cab}
        row.update({"NUM_REGIST": f"9{i:08d}", "NU_CPF": p["NU_CPF"], "NU_CNS": p["NU_CNS"], "NOME_PAC": p["NM_PACIENT"], "DT_NASC": f(p["DT_NASC"]),
                    "SEXO": p["CS_SEXO"], "COD_UF": "23", "COD_MUNIC": UNIDADES[unid], "COD_UNID": unid, "DT_PREENC": f(sin), "DT_PRISINT": f(sin),
                    "DT_DIGITA": f(dig or sin + dt.timedelta(days=2)), "IDADE": str(r.randint(1, 80)), "TP_IDADE": "3", "PCR_RESUL": res, "PCR_FLU": flu,
                    "PCR_SARS2": r.choice(["0", "1"]) if res == "1" and not flu else None, "PCR_RINO": "0" if res else None,
                    "CLASSI_FIN": r.choice(["1", "2", "4", None])})
        linhas.append([row.get(c) for c in cab])
        conta = sin.year == 2026 and sin >= D(2026, 1, 4) and unid != "2563746" and (dig or sin) <= D(2026, 12, 16)
        if conta:
            esp["fichas"] += 1
            esp["analisadas"] += res in ("1", "2")
            esp["positivas"] += res == "1"
            esp["flu_a"] += res == "1" and flu == "1"
            esp["por_unidade"][unid] = esp["por_unidade"].get(unid, 0) + 1

    for i in range(300):                                    # fichas de 2026 nas três unidades com movimento
        ficha(i, r.choice(["1111111", "1111111", "2222222", "3333333"]), D(2026, 1, 4) + dt.timedelta(days=r.randint(0, 330)))
    for i in range(300, 320):                               # unidade só com fichas de 2025
        ficha(i, "0999999", D(2025, 6, 1) + dt.timedelta(days=i - 300))
    for i in range(320, 330):                               # unidade que não é sentinela
        ficha(i, "2563746", D(2026, 5, 3) + dt.timedelta(days=i - 320))
        esp["fora_nao_sentinela"] += 1
    for i in range(330, 335):                               # digitada depois do corte
        ficha(i, "1111111", D(2026, 12, 8), dig=D(2026, 12, 17))
        esp["digitadas_depois"] += 1
    if codigo_ruim:
        linhas[0][cab.index("PCR_RESUL")] = "7"
    p = pasta / ("SG_INVENTADO_2026.dbf" if not codigo_ruim else "SG_INVENTADO_RUIM.dbf")
    escrever_dbf(p, cab, linhas)
    return p, esp


def gal(pasta: Path, semente: int = 11, lotes=((D(2025, 11, 1), D(2026, 4, 30)), (D(2026, 4, 25), D(2026, 9, 30)), (D(2026, 9, 25), D(2026, 12, 14)))) -> tuple[list[Path], dict]:
    """Lotes com sobreposição de alguns dias (as mesmas linhas aparecem nos dois lotes). Esperado: requisições de residentes
    do CE com coleta na janela, contadas uma vez; requisições com alguma detecção; requisições da SE 53/2025."""
    cab = (AQUI / "colunas_gal_68.txt").read_text(encoding="utf-8").splitlines()
    r = random.Random(semente)
    f = lambda d: d.strftime("%d-%m-%Y")
    por_dia, esp = {}, {"amostras": 0, "positivas": 0, "se53": 0, "fora_do_ce": 0, "linhas_de_subtipagem": 0}
    dia = lotes[0][0]
    while dia <= lotes[-1][1]:
        linhas = []
        for k in range(4):
            req = f"9{dia:%y%m%d}{k:02d}"
            ce = k != 3
            res = {"Influenza A": r.choice(["Detectável", "Não Detectável", "Não Detectável"]), "Rinovírus": r.choice(["Detectável", "Não Detectável"]),
                   "Vírus Sincicial Respiratório": "Detectável" if k == 0 else "Não Detectável"}
            base = {**dict.fromkeys(cab, ""), "Requisição": req, "Paciente": f"{r.choice(NOMES)} {r.choice(SOBRENOMES)} GAL", "Sexo": "FEMININO",
                    "Data de Nascimento": "01-02-1990", "Exame": "Vírus Respiratórios", "Data da Coleta": f(dia), "Data da Liberação": f(dia + dt.timedelta(days=1)),
                    "Estado de Residência": "CE" if ce else "PE", "IBGE Município de Residência": r.choice(MUNICIPIOS) if ce else "261160",
                    "Idade": "30", "Tipo Idade": "Ano(s)"}
            linhas.append({**base, **res})
            if k == 0:                                      # segunda linha da mesma requisição: subtipagem do VSR
                linhas.append({**base, "Vírus sincicial respiratório A": "Detectável"})
            dentro = INICIO <= dia <= FIM
            if dentro and ce:
                esp["amostras"] += 1
                esp["positivas"] += "Detectável" in res.values()
                esp["se53"] += D(2025, 12, 28) <= dia <= D(2026, 1, 3)
                esp["linhas_de_subtipagem"] += k == 0
            esp["fora_do_ce"] += dentro and not ce
        por_dia[dia] = linhas
        dia += dt.timedelta(days=1)
    arquivos = []
    for i, (a, b) in enumerate(lotes, 1):
        p = pasta / f"gal_inventado_lote{i}.csv"
        with open(p, "w", encoding="latin-1", newline="") as fh:
            fh.write(";".join(cab) + "\n")
            for d, linhas in por_dia.items():
                if a <= d <= b:
                    for l in linhas:
                        fh.write(";".join(l[c] for c in cab) + "\n")
        arquivos.append(p)
    return arquivos, esp
