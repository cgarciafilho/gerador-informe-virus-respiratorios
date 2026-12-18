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
    return arquivos, esp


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
