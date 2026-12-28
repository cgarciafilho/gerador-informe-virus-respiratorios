"""Tabelas auxiliares do informe: o que o texto e as reuniões costumam pedir além das seis figuras.

Mesma janela, mesmas datas de corte e mesmas regras dos números do informe (nucleo.calculo): residentes no Ceará, regra
de duplicidade, semana dos primeiros sintomas (SRAG) ou da coleta (GAL).

anos            casos de SRAG por semana epidemiológica, do ano mais antigo dos arquivos dados até o ano do informe
janelas_*       quatro últimas semanas x as quatro anteriores x as mesmas semanas do ano anterior, as três com o MESMO
                atraso de digitação (a contagem de hoje de uma janela antiga não se compara com a de uma janela recente)
atraso          quanto a contagem de uma janela de quatro semanas cresceu depois desse atraso, em 13 janelas antigas
gal_*           GAL, quatro últimas semanas: amostras, positivas e cada vírus, por idade e por região de saúde
virus_*         SRAG das quatro últimas semanas: casos, com algum vírus, cada vírus por RT-PCR, por idade
gravidade_*     SRAG do período: UTI, ventilação e óbito, por classificação final e por idade (sobre todos os casos: é piso)
obitos*         óbitos por SRAG pela semana do óbito e classificação final
sentinela       fichas de síndrome gripal das unidades sentinela no ano do informe, por semana
municipios      os 184 municípios: casos do período e das quatro últimas semanas, com a população

Sentinela por unidade: a unidade aparece pelo nome do município e, quando o município tem mais de uma, com letra A, B, C
na ordem crescente do código da unidade entre as unidades do arquivo. Nenhum código nem nome de unidade sai daqui.
Nada aqui lê ou grava arquivo de paciente; as tabelas de apoio (população, unidades fora da sentinela) vêm de tabelas/.
"""
import csv

import pandas as pd

from .calculo import (CLASSES, CLS, FORMATOS_DATA, GROUPS, SRAG_V, TABELAS, VIRUSES, Numbers, Parou, age_parts, drop_duplicates_ms,
                      epi_week, fmt_br, gal_age_parts, gal_table, parse_dates, pcr7, prepare, regions, virus_columns, week_start)

AGES = [("Menos de 1 ano", 0, 0), ("1 a 4 anos", 1, 4), ("5 a 19 anos", 5, 19), ("20 a 59 anos", 20, 59), ("60 anos ou mais", 60, 200)]
UNKNOWN = "Idade ignorada"
WINDOWS = 13                  # janelas antigas da tabela de atraso (ímpar: a mediana é uma delas)
MATURE = 8                    # semanas entre o fim de uma janela antiga e a última semana do informe

# ficha de síndrome gripal (sentinela); códigos do dicionário de dados da ficha de SG, 25/05/2023
SG_VIRUSES = {"flu_a": ("PCR_FLU", "1"), "flu_b": ("PCR_FLU", "2"), "sars2": ("PCR_SARS2", "1"), "vsr": ("PCR_VRS", "1"),
              "rino": ("PCR_RINO", "1"), "adeno": ("PCR_ADENO", "1"), "mpv": ("PCR_METAP", "1")}
SG_ALLOWED = {"PCR_RESUL": {"1", "2", "3", "4", "5", "9"}, "PCR_FLU": {"1", "2"}, "CLASSI_FIN": {"1", "2", "3", "4", "5"},
              "TP_IDADE": {"1", "2", "3"}, **{c: {"0", "1"} for c, _ in SG_VIRUSES.values() if c != "PCR_FLU"}}
SG_COLUNAS = {"COD_MUNIC", "COD_UNID", "DT_PRISINT", "DT_DIGITA", *SG_ALLOWED}
SRAG_COLUNAS = {"UTI", "SUPORT_VEN", "EVOLUCAO", "DT_EVOLUCA"}        # além das que os números do informe já pedem


def code(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().fillna("")


def populacao(ano: int, reg: pd.DataFrame) -> pd.Series:
    with open(TABELAS / "populacao_ce_municipio_ano.csv", encoding="utf-8", newline="") as fh:
        pop = pd.DataFrame(list(csv.DictReader(fh)))
    pop = pop[pop["ano"].astype(int).eq(ano)].set_index("cod_mun_res")["pop"].astype(int)
    if set(pop.index) != set(reg["cod_mun_res"]):
        raise Parou(f"a tabela de população do programa não tem o ano {ano} para os 184 municípios; peça a versão nova do programa")
    return pop


def fora_da_sentinela() -> set[str]:
    with open(TABELAS / "sentinela_unidades_fora.csv", encoding="utf-8", newline="") as fh:
        return {r["cod_unid"] for r in csv.DictReader(fh)}


def age_group(years: pd.Series) -> pd.Series:
    y, out = pd.to_numeric(years, errors="coerce"), pd.Series(UNKNOWN, index=years.index)
    for name, lo, hi in AGES:
        out[y.between(lo, hi)] = name
    return out


def srag_cases(srag: pd.DataFrame, anteriores: pd.DataFrame | None, S: dict) -> pd.DataFrame:
    """Toda ficha de SRAG digitada até o corte, sem duplicadas, de residentes no Ceará. Das exportações de anos anteriores
    entram as fichas de ano epidemiológico anterior ao da exportação mais antiga do período e que não estão nas do período."""
    ate = pd.Timestamp(S["ate"])
    new = prepare(srag)
    if anteriores is not None and len(anteriores):
        old = prepare(anteriores)
        if old["_dt"].isna().any():
            raise Parou(f"{int(old['_dt'].isna().sum())} fichas de anos anteriores sem data de primeiros sintomas válida")
        year, _ = epi_week(old["_dt"])
        old = old[year.lt(S["primeiro_ano"]) & ~old["registro_id"].isin(set(new["registro_id"]))].copy()
        d = pd.concat([old, new], ignore_index=True)
    else:
        d = new
    d = d[d["_dig"].notna() & (d["_dig"] <= ate)]
    d = drop_duplicates_ms(d)[0]
    uf = d["SG_UF"].astype("string").str.strip().eq("CE").fillna(False)
    d = d[uf & d["CO_MUN_RES"].astype("string").str.strip().str[:2].eq("23").fillna(False)].copy()
    y, w = epi_week(d["_dt"])
    d["wk"] = (y * 100 + w).astype(int)
    d["classe"] = d["CLASSI_FIN"].astype("string").str.strip().map(CLASSES).fillna("em_investigacao")
    d["mun"] = d["CO_MUN_RES"].astype("string").str.strip().str[:6]
    d["idade_g"] = age_group(age_parts(d)[0])
    d["_evo"] = parse_dates(d["DT_EVOLUCA"], FORMATOS_DATA)
    d["com_virus"] = virus_columns(d)[1][GROUPS].any(axis=1)
    p = pcr7(d)
    for v in SRAG_V:
        d[f"v_{v}"] = p[v]
    reg = regions().set_index("cod_mun_res")
    d["sr"], d["ads"] = d["mun"].map(reg["sr"]), d["mun"].map(reg["ads"])
    if d["sr"].isna().any():
        raise Parou(f"{int(d['sr'].isna().sum())} ficha(s) de SRAG com município de residência fora da regionalização")
    return d


def window(d: pd.DataFrame, last_day: pd.Timestamp, lag: int | None) -> pd.DataFrame:
    """Casos com primeiros sintomas nas quatro semanas que terminam em last_day (sábado), digitados até lag dias depois (None: todos)."""
    x = d[(d["_dt"] > last_day - pd.Timedelta(days=28)) & (d["_dt"] <= last_day)]
    return x if lag is None else x[x["_dig"] <= last_day + pd.Timedelta(days=lag)]


def ficha_table(d: pd.DataFrame, reg: pd.DataFrame) -> pd.DataFrame:
    """Fichas de SG das unidades sentinela: analisada (PCR_RESUL 1 ou 2), positiva (PCR_RESUL 1) e cada vírus marcado."""
    bad = {c: len(set(code(d[c])) - ok - {""}) for c, ok in SG_ALLOWED.items()}
    bad = {c: v for c, v in bad.items() if v}
    if bad:
        raise Parou("sentinela: código fora do dicionário em " + ", ".join(f"{c} ({n} valor(es) diferente(s))" for c, n in bad.items()))
    d = d.copy()
    d["cod_mun"] = code(d["COD_MUNIC"]).str[:6]
    d["cod_unid"] = code(d["COD_UNID"])
    d = d[~d["cod_unid"].isin(fora_da_sentinela())]
    unknown = ~d["cod_mun"].isin(set(reg["cod_mun_res"]))
    if unknown.any():
        raise Parou(f"sentinela: {int(unknown.sum())} ficha(s) com município da unidade fora da regionalização")
    if d["ano_epi"].isna().any():
        raise Parou("sentinela: ficha sem data de primeiros sintomas")
    d["semana"] = d["se"]
    res = code(d["PCR_RESUL"])
    d["a"] = res.isin(["1", "2"]).astype(int)
    for k, (c, v) in SG_VIRUSES.items():
        d[f"p_{k}"] = ((res == "1") & (code(d[c]) == v)).astype(int)
    d["p_qualquer"] = (res == "1").astype(int)
    return d


def rotulos(t: pd.DataFrame, reg: pd.DataFrame) -> dict[str, str]:
    """código da unidade -> rótulo que pode sair: município, com letra quando o município tem mais de uma unidade entre as
    fichas dadas (as do ano do informe, digitadas até o corte; D140)."""
    nome = reg.set_index("cod_mun_res")["municipio"]
    pares = t[["cod_unid", "cod_mun"]].drop_duplicates()
    if pares["cod_unid"].duplicated().any():
        raise Parou("sentinela: a mesma unidade aparece em mais de um município")
    out = {}
    for mun, g in pares.groupby("cod_mun"):
        cods = sorted(g["cod_unid"])
        if len(cods) > 26:
            raise Parou("sentinela: mais de 26 unidades no mesmo município")
        for i, u in enumerate(cods):
            out[u] = nome[mun] if len(cods) == 1 else f"{nome[mun]} {chr(65 + i)}"
    return out


def sentinel(sg: pd.DataFrame | None, bases: list[str], S: dict) -> tuple[dict | None, list | None]:
    """(tabela por semana, tabela por unidade) das fichas de SG do ano do informe, digitadas até o corte."""
    if sg is None:
        return None, None
    d = sg.copy()
    if d["registro_id"].duplicated().any():
        raise Parou(f"sentinela: ficha repetida entre os arquivos: {int(d['registro_id'].duplicated().sum())}")
    reg = regions()
    d["_dig"] = parse_dates(d["DT_DIGITA"], FORMATOS_DATA)
    d["ano_epi"], d["se"] = epi_week(parse_dates(d["DT_PRISINT"], FORMATOS_DATA).astype("datetime64[ns]"))
    d = d[d["_dig"].le(pd.Timestamp(S["ate"]))]
    t = ficha_table(d, reg)
    weeks = [w for w in S["weeks"] if w // 100 == S["ano"]]
    t["wk"] = (t["ano_epi"] * 100 + t["semana"]).astype(int)
    t = t[t["wk"].isin(weeks)].copy()
    rot = rotulos(t, reg)        # letras só entre as unidades com ficha nas semanas do ano do informe (D140)
    rows = {w: dict(fichas=int(len(g)), analisadas=int(g["a"].sum()), positivas=int(g["p_qualquer"].sum()), unidades=int(g["cod_unid"].nunique()),
                    **{v: int(g[f"p_{v}"].sum()) for v in VIRUSES}) for w, g in ((w, t[t["wk"].eq(w)]) for w in weeks)}
    semanas = dict(semanas=rows, unidades=int(t["cod_unid"].nunique()), ultima_digitacao=str(d["_dig"].max().date()), bases=bases)

    vs = [f"p_{v}" for v in VIRUSES]
    t["p_outro"] = (t["p_qualquer"].eq(1) & t[vs].sum(axis=1).eq(0)).astype(int)
    geo = reg.set_index("cod_mun_res")
    unidades = []
    for u, g in t.groupby("cod_unid"):
        m = g["cod_mun"].iloc[0]
        agg = g.groupby("semana")[["a", "p_qualquer", *vs, "p_outro"]].sum()
        agg.insert(0, "fichas", g.groupby("semana").size())
        unidades.append(dict(unidade=rot[u], mun=geo["municipio"][m], sr=geo["sr"][m],
                             semanas={int(w): {k.removeprefix("p_").replace("qualquer", "positivas"): int(v) for k, v in r.items()}
                                      for w, r in agg.rename(columns={"a": "analisadas"}).iterrows()}))
    unidades.sort(key=lambda x: x["unidade"])
    if sum(w["fichas"] for x in unidades for w in x["semanas"].values()) != sum(w["fichas"] for w in rows.values()):
        raise Parou("sentinela: o total por unidade é diferente do total por semana")
    return semanas, unidades


def compute(srag: pd.DataFrame, anteriores: pd.DataFrame | None, gal: pd.DataFrame, sg: pd.DataFrame | None, bases_sg: list[str],
            S: dict, numero: int) -> dict:
    """S: as séries do informe (nucleo.calculo.compute), com as chaves de semana em texto, mais S["primeiro_ano"] (ano da
    exportação mais antiga do período) e S["anos_desde"] (ano da exportação mais antiga de todas, onde começa a tabela anos)."""
    weeks, last4, year = S["weeks"], S["last4"], S["ano"]
    ate = pd.Timestamp(S["ate"])
    end = week_start(year, S["se"]) + pd.Timedelta(days=6)
    lag = int((ate - end).days)
    reg = regions()
    pop = populacao(year, reg)
    d = srag_cases(srag, anteriores, S)
    per, four = d[d["wk"].isin(weeks)], d[d["wk"].isin(last4)]
    total, total4 = (sum(sum(S["classe"][str(w)].values()) for w in ws) for ws in (weeks, last4))
    if (len(per), len(four)) != (total, total4):
        raise Parou(f"tabelas auxiliares: total de casos diferente do informe ({len(per)} x {total} no período, {len(four)} x {total4} nas quatro semanas)")
    if len(window(d, end, None)) != len(four):
        raise Parou("tabelas auxiliares: a janela de quatro semanas por data é diferente da janela por semana")

    T: dict = {}
    T["anos"] = {str(y): {str(w): int(n) for w, n in d[d["wk"].floordiv(100).eq(y)]["wk"].mod(100).value_counts().sort_index().items() if y < year or w <= S["se"]} for y in range(S["anos_desde"], year + 1)}

    # as três janelas, com o mesmo atraso
    same_week = week_start(year - 1, last4[-1] % 100) + pd.Timedelta(days=6)
    W = {"atual": end, "anterior": end - pd.Timedelta(days=28), "ano_anterior": same_week}
    frames = {k: window(d, v, lag) for k, v in W.items()}
    if len(frames["atual"]) != len(four):
        raise Parou("tabelas auxiliares: a janela atual perdeu casos com o atraso do próprio informe")

    def block(col, names, popof):
        return [dict(nome=n, **{k: int(f[col].eq(n).sum()) for k, f in frames.items()}, pop=int(popof[n])) for n in names]
    r2 = reg.assign(pop=reg["cod_mun_res"].map(pop))
    T["janelas_sr"] = block("sr", sorted(r2["sr"].unique()), r2.groupby("sr")["pop"].sum())
    T["janelas_ads"] = [dict(x, sr=r2.drop_duplicates("ads").set_index("ads")["sr"][x["nome"]]) for x in block("ads", sorted(r2["ads"].unique()), r2.groupby("ads")["pop"].sum())]
    T["janelas_total"] = dict(nome="Ceará", **{k: len(f) for k, f in frames.items()}, pop=int(pop.sum()))
    T["janelas_def"] = {k: dict(fim=str(v.date()), digitado_ate=str((v + pd.Timedelta(days=lag)).date())) for k, v in W.items()} | {"atraso_dias": lag}

    # crescimento das janelas antigas
    growth = []
    for i in range(MATURE, MATURE + WINDOWS):
        e = end - pd.Timedelta(days=7 * i)
        a0, a1 = len(window(d, e, lag)), len(window(d, e, None))
        if a0 == 0:
            raise Parou("tabelas auxiliares: janela antiga sem nenhum caso digitado no prazo; não dá para calcular o crescimento")
        y, s = epi_week(pd.Series([e]))
        growth.append(dict(fim_se=int(y.iloc[0]) * 100 + int(s.iloc[0]), no_prazo=a0, hoje=a1, razao=a1 / a0))
    T["atraso"] = growth

    # GAL
    allw = gal_table(gal, pd.Timestamp(S["ate_gal"]))
    g = allw[allw["a_qualquer"].eq(1) & allw["wk"].isin(last4)].copy()
    if len(g) != sum(S["gal"][str(w)]["amostras"] for w in last4):
        raise Parou("tabelas auxiliares: amostras do GAL das quatro semanas diferentes do informe")
    raw = gal.drop_duplicates("gal_req_id").set_index("gal_req_id")     # uma idade por requisição (primeira linha)
    ids = g["gal_req_id"] if "gal_req_id" in g.columns else pd.Series(g.index, index=g.index)
    g["idade_g"] = age_group(gal_age_parts(raw)[0].reindex(ids.values).set_axis(g.index))
    g["sr"] = g["cod_mun"].map(reg.set_index("cod_mun_res")["sr"])
    cols = {"amostras": "a_qualquer", "positivas": "p_qualquer", **{v: f"p_{v}" for v in VIRUSES}}
    by = lambda col, names: [dict(nome=n, **{k: int(g.loc[g[col].eq(n), c].sum()) for k, c in cols.items()}) for n in names if g[col].eq(n).any()]
    T["gal_idade"] = by("idade_g", [n for n, *_ in AGES] + [UNKNOWN])
    T["gal_sr"] = by("sr", sorted(reg["sr"].unique()))
    allw = allw[allw["a_qualquer"].eq(1)]
    prev_weeks = [int(y) * 100 + int(s) for y, s in zip(*epi_week(pd.Series([week_start(year, S["se"]) - pd.Timedelta(days=7 * i) for i in range(7, 3, -1)])))]
    year_weeks = [w - 100 for w in last4]
    T["gal_janelas"] = {k: dict(semanas=ws, **{c: int(allw.loc[allw["wk"].isin(ws), col].sum()) for c, col in cols.items()}) for k, ws in (("ano_anterior", year_weeks), ("anterior", prev_weeks), ("atual", last4))}
    T["gal_total"] = dict(nome="Ceará", **{k: int(g[c].sum()) for k, c in cols.items()})

    # vírus e gravidade
    vcols = {"casos": None, "com_virus": "com_virus", **{v: f"v_{v}" for v in SRAG_V}}
    count = lambda x: {k: int(len(x) if c is None else (x["com_virus"] & x[c]).sum()) for k, c in vcols.items()}
    T["virus_idade"] = [dict(nome=n, **count(four[four["idade_g"].eq(n)])) for n in [n for n, *_ in AGES] + [UNKNOWN] if four["idade_g"].eq(n).any()]
    T["virus_total"] = dict(nome="Ceará", **count(four))
    T["com_virus_semana"] = {str(w): int((per["wk"].eq(w) & per["com_virus"]).sum()) for w in weeks}
    cd = lambda c: per[c].astype("string").str.strip().fillna("")
    sev = per.assign(uti=cd("UTI").eq("1"), uti_sem=~cd("UTI").isin(["1", "2"]), vni=cd("SUPORT_VEN").eq("2"), vi=cd("SUPORT_VEN").eq("1"), ven_sem=~cd("SUPORT_VEN").isin(["1", "2", "3"]),
                     obito=cd("EVOLUCAO").eq("2"), obito_outras=cd("EVOLUCAO").eq("3"), evo_sem=~cd("EVOLUCAO").isin(["1", "2", "3"]))
    sc = ["uti", "uti_sem", "vi", "vni", "ven_sem", "obito", "obito_outras", "evo_sem"]
    sevrow = lambda n, x: dict(nome=n, casos=len(x), **{k: int(x[k].sum()) for k in sc})
    T["gravidade_classe"] = [sevrow(c, sev[sev["classe"].eq(c)]) for c in CLS]
    T["gravidade_idade"] = [sevrow(n, sev[sev["idade_g"].eq(n)]) for n in [n for n, *_ in AGES] + [UNKNOWN] if sev["idade_g"].eq(n).any()]
    T["gravidade_total"] = sevrow("Ceará", sev)

    # óbitos pela semana do óbito, qualquer semana de sintomas
    ob = d[d["EVOLUCAO"].astype("string").str.strip().eq("2")]
    T["obitos_sem_data"] = int((ob["_evo"].isna() & ob["wk"].isin(weeks)).sum())
    ob = ob[ob["_evo"].notna()].copy()
    y, s = epi_week(ob["_evo"].astype("datetime64[ns]"))
    ob["wko"] = (y * 100 + s).astype(int)
    ob = ob[ob["wko"].isin(weeks)]
    T["obitos"] = {str(w): {c: int((ob["wko"].eq(w) & ob["classe"].eq(c)).sum()) for c in CLS} for w in weeks}
    T["obitos_idade"] = [dict(nome=n, obitos=int(ob["idade_g"].eq(n).sum())) for n in [n for n, *_ in AGES] + [UNKNOWN] if ob["idade_g"].eq(n).any()]

    T["sentinela"], unidades = sentinel(sg, bases_sg, S)
    m4, mp = four["mun"].value_counts(), per["mun"].value_counts()
    T["municipios"] = [dict(cod=r.cod_mun_res, nome=r.municipio, ads=r.ads, sr=r.sr, pop=int(pop[r.cod_mun_res]), casos_periodo=int(mp.get(r.cod_mun_res, 0)), casos4=int(m4.get(r.cod_mun_res, 0)))
                       for r in reg.sort_values("municipio").itertuples()]

    # números que o texto costuma citar
    N = Numbers()
    base = f"casos de SRAG do informe nº {numero} (residentes no CE, sem duplicadas, DT_DIGITA até {S['ate']})"
    for k, lab in (("atual", "quatro últimas semanas"), ("anterior", "quatro semanas anteriores"), ("ano_anterior", "mesmas semanas do ano anterior")):
        x = T["janelas_def"][k]
        N.count(f"janela.{k}", T["janelas_total"][k], "E21", f"casos de SRAG, {lab}, mesmo atraso de digitação", f"{base}, DT_SIN_PRI nos 28 dias até {x['fim']} e DT_DIGITA até {x['digitado_ate']}")
    ratios = sorted(growth, key=lambda x: x["razao"])
    for k, x in (("min", ratios[0]), ("mediana", ratios[WINDOWS // 2]), ("max", ratios[-1])):
        N[f"cresce.{k}"] = dict(valor=100 * (x["razao"] - 1), num=x["hoje"], den=x["no_prazo"], est="E21", o_que=f"crescimento da contagem de quatro semanas depois de {lag} dias, {k} de {WINDOWS} janelas", casas=0,
                                regra=f"{k} de (casos de hoje ÷ casos com DT_DIGITA até {lag} dias depois do fim da janela − 1), nas {WINDOWS} janelas de 28 dias terminadas de {MATURE} a {MATURE + WINDOWS - 1} semanas antes de {end.date()}",
                                regra_den=f"casos da mesma janela com DT_DIGITA até {lag} dias depois do fim")
    J = T["gal_janelas"]
    for v, col in VIRUSES.items():
        for k, x in J.items():
            rule = f"requisições com Estado de Residência = CE, Data da Liberação até {S['ate_gal']}, semana de Data da Coleta de {x['semanas'][0]} a {x['semanas'][-1]}, com Detectável ou Não Detectável em pelo menos um dos sete vírus"
            if x["amostras"]:
                N.pct(f"gal.{v}.{k}", x[v], x["amostras"], "E3", f"positividade de {v}, {x['semanas'][0]} a {x['semanas'][-1]}", f"entre as do denominador, {col} = Detectável", rule)
    grav = T["gravidade_total"]
    for k, lab, est, rule in (("uti", "com internação em UTI", "E19", "UTI = 1"), ("vi", "com ventilação invasiva", "E19", "SUPORT_VEN = 1"), ("evo_sem", "sem evolução informada", "E19", "EVOLUCAO vazio ou 9")):
        N.pct(f"grav.{k}", grav[k], grav["casos"], est, f"casos de SRAG do período {lab}", f"entre as do denominador, {rule}", f"{base}, semana de DT_SIN_PRI de {weeks[0]} a {weeks[-1]}")
    no, no4 = len(ob), int(ob["wko"].isin(last4).sum())
    for k, n, ws in (("periodo", no, weeks), ("quatro", no4, last4)):
        N.count(f"obitos.{k}", n, "E16", f"óbitos por SRAG, semana do óbito {ws[0]} a {ws[-1]}", f"EVOLUCAO = 2 entre as fichas de residentes no CE, sem duplicadas, DT_DIGITA até {S['ate']}, semana de DT_EVOLUCA de {ws[0]} a {ws[-1]}")
    old60 = int(ob["idade_g"].eq("60 anos ou mais").sum())
    if no:
        N.pct("obitos.60mais", old60, no, "E16", "óbitos por SRAG do período em pessoas de 60 anos ou mais", "entre os do denominador, idade de 60 anos ou mais", N["obitos.periodo"]["regra"])
    if T["sentinela"]:
        w = T["sentinela"]["semanas"]
        for k, ks in (("ano", list(w)), ("quatro", [x for x in w if x in last4])):
            if not ks:
                continue
            n, pos = sum(w[x]["analisadas"] for x in ks), sum(w[x]["positivas"] for x in ks)
            rule = f"fichas de SG das unidades sentinela, semana de DT_PRISINT de {ks[0]} a {ks[-1]}, DT_DIGITA até {S['ate']}"
            N.count(f"sg.{k}.fichas", sum(w[x]["fichas"] for x in ks), "E4", f"fichas de SG sentinela, {ks[0]} a {ks[-1]}", rule)
            if n:
                N.pct(f"sg.{k}.positividade", pos, n, "E4", f"positividade na sentinela, {ks[0]} a {ks[-1]}", "entre as do denominador, PCR_RESUL = 1", rule + " com PCR_RESUL = 1 ou 2")
    for v in N.values():
        v["texto"] = fmt_br(v["valor"], v["casas"]) + ("%" if v["regra_den"] else "")
    return dict(tabelas=T, numeros=N, atraso_dias=lag, sentinela_unidades=unidades)
