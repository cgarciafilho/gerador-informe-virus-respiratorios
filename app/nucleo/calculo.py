"""Cálculo dos números e das séries do informe de vírus respiratórios.

Entram duas tabelas já preparadas em memória (nucleo.preparo): as fichas de SRAG hospitalizado e as linhas de exame do GAL,
com as colunas de pessoa, requisição e idade calculadas. Sai um dicionário de números (com numerador, denominador e a regra
em palavras) e as séries semanais de cada figura. Nada aqui lê ou grava arquivo.

Regras: SRAG de residentes no Ceará, pela semana dos primeiros sintomas, sem a segunda ficha da mesma pessoa em menos de
30 dias, digitadas até o corte; GAL por requisição, residentes no Ceará, semana da coleta, liberado até o corte; vírus na
SRAG = casos com o vírus por RT-PCR sobre os casos com algum vírus na ficha.

Duas regras vêm dos scripts de SRAG da CGCOVID, do Ministério da Saúde (https://gitlab.com/cgcovid/dados-publicos, pasta
"Scripts/Srag Nacional", licença MIT; citação e licença em referencias/), reescritas em Python, sem cópia de código:
a de fichas duplicadas (dedup, drop_duplicates_ms) e a dos campos que identificam cada vírus (agents). As diferenças em
relação ao Ministério estão no LEIA-ME, em "Fontes e referências".
"""
import csv
from pathlib import Path

import pandas as pd

TABELAS = Path(__file__).resolve().parent.parent / "tabelas"


class Parou(Exception):
    """Condição que impede a rodada; a mensagem diz o que fazer."""


FORMATOS_DATA = ['%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y', '%Y%m%d', '%d%m%Y']
POP_BANDS = ['0', '1', '2-4', '5-9', '10-14', '15-19', '20-24', '25-29', '30-34', '35-39', '40-44', '45-49', '50-54', '55-59', '60-64', '65-69', '70-74', '75-79', '80+']
CLASSES = {'1': 'influenza', '2': 'outro_virus', '3': 'outro_agente', '4': 'nao_especificado', '5': 'covid19'}
GENERATED = ['ano_nasc', 'classi_out_cat', 'do_id', 'ds_an_out_cat', 'ds_pcr_out_cat', 'fluasu_out_cat', 'flubli_out_cat', 'gal_req_id', 'idade_anos', 'idade_anos_data_ref', 'pessoa_id', 'pessoa_id_cns', 'pessoa_id_cpf', 'pessoa_id_nns', 'pessoa_id_regra', 'registro_id']
BANDS = ['0 a 6 meses', '7 a 11 meses', '1 a 4', '5 a 9', '10 a 19', '20 a 29', '30 a 39', '40 a 49', '50 a 59', '60 a 69', '70+', 'ign']
GROUPS = ['covid', 'flu_a', 'flu_b', 'vsr', 'rino', 'adeno', 'mpv', 'outros']
UNIT = 'gal_req_id'
VIRUSES = {'flu_a': 'Influenza A', 'flu_b': 'Influenza B', 'sars2': 'Coronavírus SARS-CoV2', 'vsr': 'Vírus Sincicial Respiratório', 'rino': 'Rinovírus', 'adeno': 'Adenovírus', 'mpv': 'Metapneumovírus'}
SUBTYPES = {'A': 'Vírus sincicial respiratório A', 'B': 'Vírus sincicial respiratório B'}
VALUES = {'Detectável': 1, 'Não Detectável': 0}
INCONCLUSIVE = 'Inconclusivo'
CLS = list(CLASSES.values()) + ["em_investigacao"]
SRAG_V = ["covid", "flu_a", "flu_b", "vsr", "rino", "adeno", "mpv"]
INFORME_BANDS = [b for b in BANDS if b != "ign"]
SLUG = {b: b.replace(" meses", "m").replace(" ", "").replace("+", "mais") for b in INFORME_BANDS}


def pop_band(years):
    """Vectorised: completed years (0 to 80, 80 = 80 and over) -> POP_BANDS label."""
    import pandas as pd
    bins = [-0.5, 0.5, 1.5, 4.5] + [a + 4.5 for a in range(5, 80, 5)] + [float("inf")]
    return pd.cut(pd.to_numeric(years, errors="coerce"), bins=bins, labels=POP_BANDS).astype("object")


def event_band(years, months, days):
    """Vectorised: completed years; for the first year, completed months; for the first month, completed days
    -> EVENT_BANDS label ("ign" if unknown). A first-month age without days (SIVEP: TP_IDADE = 2 and NU_IDADE_N = 0)
    goes to "<1m-sd": it counts in "<6 meses" but not in "<28 dias" or "<7 dias" (T14, 2026-10-02)."""
    import pandas as pd
    out = pop_band(years)
    y = pd.to_numeric(years, errors="coerce")
    m = pd.to_numeric(months, errors="coerce")
    d = pd.to_numeric(days, errors="coerce")
    out[y.ge(80) & y.lt(85)] = "80-84"
    out[y.ge(85)] = "85+"
    first = y.eq(0)
    out = out.where(~first, None)
    out[first & m.lt(1) & d.lt(7)] = "<7d"
    out[first & m.lt(1) & d.ge(7) & d.lt(28)] = "7-27d"
    out[first & m.lt(1) & d.ge(28)] = "28d-5m"
    out[first & m.eq(0) & d.isna()] = "<1m-sd"
    out[first & m.ge(1) & m.lt(6)] = "28d-5m"
    out[first & m.ge(6) & m.lt(12)] = "6-11m"
    return out.fillna("ign")


def fmt_br(value, places: int = 0) -> str:
    """Format a number the pt-BR way: 1.234,5"""
    s = f"{float(value):,.{places}f}"
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def epi_week(dt: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Sunday-to-Saturday weeks; year = year of the Wednesday; week 1 = the week whose Wednesday is in that year."""
    wed = dt - pd.to_timedelta((dt.dt.dayofweek + 1) % 7, unit="D") + pd.Timedelta(days=3)
    year = wed.dt.year
    first_wed = pd.to_datetime(year.astype("Int64").astype("string") + "-01-01", errors="coerce")   # empty date -> NaT
    first_wed = first_wed + pd.to_timedelta((2 - first_wed.dt.dayofweek) % 7, unit="D")
    week = (wed - first_wed).dt.days // 7 + 1
    return year.astype("Int64"), week.astype("Int64")


def dedup(d: pd.DataFrame, key: str) -> pd.Series:
    """Rows to drop by the MS rule within groups of (key, pessoa_id_nns); rows without key are never dropped.

    Source of the rule: Ministério da Saúde, CGCOVID, "Scripts/Srag Nacional/README.txt", "Etapa 1: limpeza de duplicidade"
    (a record less than 30 days after the previous one of the same person is dropped; first by CPF, then by CNS). Here the
    group does not include the mother's name, and "most complete" counts only the columns this program reads."""
    g = d[d[key].notna()].sort_values([key, "pessoa_id_nns", "_dt", "_filled"], ascending=[True, True, True, False],
                                      na_position="last")
    prev = g.groupby([key, "pessoa_id_nns"], dropna=False)["_dt"].shift()
    gap = (g["_dt"] - prev).dt.days
    return pd.Series(gap < 30, index=g.index).reindex(d.index, fill_value=False)


def age_parts(df: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Age at symptom onset: years from idade_anos (birth date, computed by deidentify.py), or the age of the form when
    TP_IDADE = 3 (years); for the first year, months and days from the form (TP_IDADE 1 = days, 2 = months)."""
    nan = float("nan")
    ia = pd.to_numeric(df["idade_anos"], errors="coerce")
    n = pd.to_numeric(df["NU_IDADE_N"], errors="coerce")
    tp = df["TP_IDADE"].astype("string").str.strip()
    years = ia.where(ia.notna(), n.where(tp.eq("3").fillna(False)))
    years = years.where(~(years.isna() & tp.isin(["1", "2"]).fillna(False)), 0)
    months = pd.Series(nan, index=df.index)
    months[tp.eq("1").fillna(False)] = 0
    ok_m = tp.eq("2").fillna(False) & n.between(0, 11)
    months[ok_m] = n[ok_m]
    days = n.where(tp.eq("1").fillna(False) & n.ge(0))
    return years, months, days


def drop_duplicates_ms(d: pd.DataFrame) -> tuple[pd.DataFrame, int, int]:
    drop_cpf = dedup(d, "pessoa_id_cpf")
    kept = d[~drop_cpf]
    drop_cns = dedup(kept, "pessoa_id_cns")
    return kept[~drop_cns], int(drop_cpf.sum()), int(drop_cns.sum())


def parse_dates(s: pd.Series, formats: list[str]) -> pd.Series:
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[s]")   # seconds: typos such as year 2320 fit
    t = s.astype("string").str.strip()
    for fmt in formats:
        missing = out.isna() & t.notna() & (t != "")
        if not missing.any():
            break
        out[missing] = pd.to_datetime(t[missing], format=fmt, errors="coerce").astype("datetime64[s]")
    out[(out.dt.year < 1880) | (out.dt.year > 2100)] = pd.NaT
    return out


def pcr7(d: pd.DataFrame) -> pd.DataFrame:
    eq = lambda col, vals: d[col].astype("string").str.strip().isin(vals).fillna(False)
    return pd.DataFrame({"covid": eq("PCR_SARS2", {"1"}), "flu_a": eq("TP_FLU_PCR", {"1"}), "flu_b": eq("TP_FLU_PCR", {"2"}),
                         "vsr": eq("PCR_VSR", {"1"}), "rino": eq("PCR_RINO", {"1"}), "adeno": eq("PCR_ADENO", {"1"}),
                         "mpv": eq("PCR_METAP", {"1"})}, index=d.index)


def informe_band(df: pd.DataFrame) -> pd.Series:
    years, months, days = age_parts(df)
    band = pd.Series("ign", index=df.index)
    first = years.eq(0)
    m = months.where(months.notna(), (days // 30).where(days.notna()))
    band[first & m.le(6)] = "0 a 6 meses"
    band[first & m.between(7, 11)] = "7 a 11 meses"
    for lo, hi, name in [(1, 4, "1 a 4"), (5, 9, "5 a 9"), (10, 19, "10 a 19"), (20, 29, "20 a 29"), (30, 39, "30 a 39"),
                         (40, 49, "40 a 49"), (50, 59, "50 a 59"), (60, 69, "60 a 69"), (70, 200, "70+")]:
        band[years.between(lo, hi)] = name
    return band


def _eq(d: pd.DataFrame, col: str, values: set[str]) -> pd.Series:
    if col not in d.columns:
        raise Parou(f"coluna {col} ausente na base")
    return d[col].astype("string").str.strip().isin(values).fillna(False)


def agents(d: pd.DataFrame) -> pd.DataFrame:
    """One boolean column per MS agent group (10 groups: outros split in para, boca, outro for the co-detection count).

    Source of the conditions: Ministério da Saúde, CGCOVID, "Scripts/Srag Nacional/Script 1. LimpezaClassificao.R"
    (covid_caso, influenza_*_caso, vsr_caso, adenovirus_caso, rinovirus_caso, metapneumo_caso, parainfluenza_caso,
    bocavirus_caso, outros_virus_caso), rewritten in Python. Here influenza A and B are counted by virus, not by subtype
    or lineage."""
    one = lambda *cols: pd.concat([_eq(d, c, {"1"}) for c in cols], axis=1).any(axis=1)
    return pd.DataFrame({
        "covid": one("PCR_SARS2", "AN_SARS2") | _eq(d, "CLASSI_FIN", {"5"}),
        "flu_a": _eq(d, "PCR_FLUASU", {"1", "2", "3", "4", "5", "6"}) | _eq(d, "TP_FLU_PCR", {"1"}) | _eq(d, "TP_FLU_AN", {"1"}),
        "flu_b": _eq(d, "PCR_FLUBLI", {"1", "2"}) | _eq(d, "TP_FLU_PCR", {"2"}) | _eq(d, "TP_FLU_AN", {"2"}),
        "vsr": one("PCR_VSR", "AN_VSR"), "rino": one("PCR_RINO"), "adeno": one("PCR_ADENO", "AN_ADENO"), "mpv": one("PCR_METAP"),
        "para": one("PCR_PARA1", "PCR_PARA2", "PCR_PARA3", "PCR_PARA4", "AN_PARA1", "AN_PARA2", "AN_PARA3"),
        "boca": one("PCR_BOCA"), "outro": one("PCR_OUTRO", "AN_OUTRO"),
    }, index=d.index)


def virus_columns(d: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame]:
    """(exclusive category per record, one boolean column per chart group)."""
    a = agents(d)
    n = a.sum(axis=1)
    g = a[GROUPS[:-1]].assign(outros=a[["para", "boca", "outro"]].any(axis=1))
    single = g.idxmax(axis=1).where(g.any(axis=1))
    cat = pd.Series("sem_virus", index=d.index).where(n == 0, single.where(n == 1, "codeteccao"))
    return cat, g


def gal_age_parts(d: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    n = pd.to_numeric(d["Idade"], errors="coerce")
    unit = d["Tipo Idade"]
    years = n.where(unit.eq("Ano(s)"))
    months = n.where(unit.eq("Mês(es)"))
    days = n.where(unit.eq("Dia(s)")).fillna((0 * n).where(unit.eq("Hora(s)")))   # hours -> day 0 (T19)
    years = years.fillna((months // 12).where(months.notna())).fillna(0.0 * days)   # months -> years 0..; days -> 0
    months = months.where(months.isna(), months % 12).where(years.eq(0)).fillna(0.0 * days)
    return years, months, days


def first_sunday(df: pd.DataFrame) -> pd.Timestamp:
    """Sunday that opens the first complete week: on or after the earliest release date of the base (D100)."""
    first = pd.to_datetime(df["Data da Liberação"], format="%Y-%m-%d", errors="raise").min()
    return first + pd.Timedelta(days=(6 - first.dayofweek) % 7)


def sample_table(df: pd.DataFrame, reg: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """One row per requisition with week, municipality, band and, per virus, analysed (0/1) and positive (0/1)."""
    info = {"linhas": len(df)}
    bad = {c: sorted(set(df[c].dropna()) - set(VALUES) - {INCONCLUSIVE}) for c in list(VIRUSES.values()) + list(SUBTYPES.values())}
    bad = {c: v for c, v in bad.items() if v}
    if bad:
        raise Parou(f"valores de resultado fora de Detectável/Não Detectável: {bad}")
    d = df[df["Estado de Residência"].eq("CE")].copy()
    info["fora_do_ce"] = len(df) - len(d)
    d["cod_mun"] = d["IBGE Município de Residência"].astype(str).str[:6]
    known = d["cod_mun"].isin(set(reg["cod_mun_res"]))
    info["ce_sem_municipio_valido"] = int((~known).sum())
    d = d[known]
    dt = pd.to_datetime(d["Data da Coleta"], format="%Y-%m-%d", errors="coerce")
    dt = dt.fillna(pd.to_datetime(d["Data da Coleta"], format="%d-%m-%Y", errors="coerce"))   # test base of 2026-10-06
    info["sem_data_coleta"] = int(dt.isna().sum())
    info["ultima_coleta"] = str(dt.max().date())
    start = first_sunday(df)                                                         # D100
    info["primeira_semana_de"] = str(start.date())
    info["requisicoes_antes_do_inicio"] = int(d.loc[dt < start, UNIT].nunique())
    keep = dt.notna() & (dt >= start)
    d, dt = d[keep].copy(), dt[keep]
    d["ano_epi"], d["semana"] = epi_week(dt)
    d["faixa"] = event_band(*gal_age_parts(d))
    for k, c in {**VIRUSES, **{f"sub_{s}": c for s, c in SUBTYPES.items()}}.items():
        info.setdefault("inconclusivos", 0)
        info["inconclusivos"] += int(d[c].eq(INCONCLUSIVE).sum())
        d[f"a_{k}"] = (d[c].notna() & d[c].ne(INCONCLUSIVE)).astype(int)
        d[f"p_{k}"] = d[c].map(VALUES).fillna(0).astype(int)
    keys = [UNIT]
    attrs = d.groupby(keys)[["ano_epi", "semana", "cod_mun", "faixa"]].nunique()
    info["requisicoes_com_atributos_divergentes"] = int((attrs > 1).any(axis=1).sum())   # first row wins
    flags = [c for c in d.columns if c.startswith(("a_", "p_"))]
    s = d.groupby(keys).agg({**{c: "max" for c in flags}, "ano_epi": "first", "semana": "first", "cod_mun": "first",
                             "faixa": "first"}).reset_index()
    s["a_qualquer"] = s[[f"a_{k}" for k in VIRUSES]].max(axis=1)
    s["p_qualquer"] = s[[f"p_{k}" for k in VIRUSES]].max(axis=1)
    info["requisicoes"] = len(s)
    info["requisicoes_no_painel"] = int(s["a_qualquer"].sum())
    info["requisicoes_so_subtipagem_vsr"] = int(((s["a_qualquer"] == 0) & (s[["a_sub_A", "a_sub_B"]].max(axis=1) == 1)).sum())
    return s, info


def week_start(ano: int, se: int) -> pd.Timestamp:
    """Sunday of an epidemiological week; stops when the year does not have that week."""
    d = pd.Series(pd.date_range(f"{ano - 1}-12-20", f"{ano + 1}-01-10"))
    y, s = epi_week(d)
    hit = d[(y == ano) & (s == se)]
    if hit.empty:
        raise Parou(f"a SE {se} de {ano} não existe")
    return hit.iloc[0]


def week_list(ano: int, se: int) -> list[int]:
    """Weeks (yyyyww) from the same week of the previous year (week 52 when it had no 53) to the last one."""
    last_prev = int(epi_week(pd.Series([pd.Timestamp(f"{ano - 1}-12-28")]))[1].iloc[0])
    days = pd.Series(pd.date_range(week_start(ano - 1, min(se, last_prev)), week_start(ano, se), freq="7D"))
    y, s = epi_week(days)
    return [int(a) * 100 + int(b) for a, b in zip(y, s)]


def gal_weekly(t: pd.DataFrame, weeks: list[int], vazia: bool = False) -> pd.DataFrame:
    """vazia=True (região de saúde): semana sem amostra vale 0; no estado a rodada para."""
    t = t[t["a_qualquer"].eq(1) & t["wk"].isin(weeks)]
    g = pd.DataFrame({"wk": t["wk"], "amostras": 1, "positivas": t["p_qualquer"], **{v: t[f"p_{v}"] for v in VIRUSES}})
    g = g.groupby("wk").sum().reindex(weeks)
    if vazia:
        g = g.fillna(0)
    if g["amostras"].isna().any():
        raise Parou(f"GAL: semana sem nenhuma amostra: {list(g.index[g['amostras'].isna()])}")
    return g.astype(int)


class Numbers(dict):
    """key -> {valor, num, den, texto, estimando, regra...}; percentages keep numerator and denominator."""

    def count(self, key, n, est, what, rule, rule_den=None):
        self[key] = dict(valor=int(n), texto=fmt_br(int(n), 0), num=int(n), den=None, est=est, o_que=what, regra=rule, regra_den=rule_den, casas=0)

    def pct(self, key, n, den, est, what, rule, rule_den):
        v = 100 * int(n) / int(den)
        self[key] = dict(valor=v, texto=fmt_br(v, 1) + "%", num=int(n), den=int(den), est=est, o_que=what, regra=rule, regra_den=rule_den, casas=1)


def regions() -> pd.DataFrame:
    """Municípios do Ceará com área descentralizada (ADS) e região de saúde (SR)."""
    with open(TABELAS / "regioes_saude_ce.csv", encoding="utf-8", newline="") as fh:
        reg = pd.DataFrame(list(csv.DictReader(fh)))[["cod6", "nome_lista", "ads", "sr"]]
    if len(reg) != 184 or reg["cod6"].duplicated().any() or reg[["ads", "sr"]].isna().any().any() or reg[["ads", "sr"]].eq("").any().any():
        raise Parou(f"regionalização: esperados 184 municípios com ADS e SR, achados {len(reg)}")
    return reg.rename(columns={"cod6": "cod_mun_res", "nome_lista": "municipio"})


def prepare(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d["_dt"] = parse_dates(d["DT_SIN_PRI"], FORMATOS_DATA)
    d["_not"] = parse_dates(d["DT_NOTIFIC"], FORMATOS_DATA)
    d["_dig"] = parse_dates(d["DT_DIGITA"], FORMATOS_DATA)
    sivep_cols = [c for c in d.columns if c not in GENERATED and not c.startswith("_")]
    d["_filled"] = d[sivep_cols].notna().sum(axis=1)
    return d


def gal_table(gal: pd.DataFrame, ate: pd.Timestamp) -> pd.DataFrame:
    rel = pd.to_datetime(gal["Data da Liberação"])
    if rel.max() < ate:
        raise Parou(f"GAL: o último resultado liberado nos lotes é de {rel.max():%d/%m/%Y}, antes da data de corte do GAL pedida ({ate:%d/%m/%Y}). "
                    f"Rode de novo com a data do GAL até {rel.max():%d/%m/%Y}, ou inclua o lote que falta")
    s, _ = sample_table(gal[rel <= ate], regions())
    return s.assign(wk=(s["ano_epi"] * 100 + s["semana"]).astype(int))


def srag_table(srag: pd.DataFrame, ate: pd.Timestamp, weeks: list[int]) -> pd.DataFrame:
    """srag: fichas das exportações, concatenadas na ordem dos arquivos, com as colunas calculadas pelo preparo."""
    if srag["registro_id"].duplicated().any():
        raise Parou(f"ficha repetida entre as exportações: {int(srag['registro_id'].duplicated().sum())}")
    d = prepare(srag)
    if d["_dig"].max() < ate:
        raise Parou(f"SIVEP: a última digitação é de {d['_dig'].max().date()}, antes de {ate.date()}")
    x = d[d["_dig"].notna() & (d["_dig"] <= ate)]
    x = drop_duplicates_ms(x)[0]
    uf = x["SG_UF"].astype("string").str.strip().eq("CE").fillna(False)
    mun = x["CO_MUN_RES"].astype("string").str.strip().str[:2].eq("23").fillna(False)
    x = x[uf & mun].copy()
    x["ano_epi"], x["semana"] = epi_week(x["_dt"])
    x["wk"] = (x["ano_epi"].astype(float) * 100 + x["semana"].astype(float))
    x = x[x["wk"].isin(weeks)].copy()
    x["wk"] = x["wk"].astype(int)
    x["classe"] = x["CLASSI_FIN"].astype("string").str.strip().map(CLASSES).fillna("em_investigacao")
    x["faixa"] = informe_band(x)
    x["sexo"] = x["CS_SEXO"].astype("string").str.strip().str.upper()
    x["mun"] = x["CO_MUN_RES"].astype("string").str.strip().str[:6]
    _, g = virus_columns(x)
    x["com_virus"] = g[GROUPS].any(axis=1)
    p = pcr7(x)
    for v in SRAG_V:
        x[f"v_{v}"] = p[v]
    return x


def figure_series(x: pd.DataFrame, w: pd.DataFrame, weeks: list[int], last4: list[int], name: dict[str, str]) -> dict:
    """The series the six figures are drawn from, for the state or for one health region (same rule, x and w already filtered)."""
    f = x[x["wk"].isin(last4)]
    known = f["mun"].value_counts()
    order = sorted(known.items(), key=lambda kv: (-kv[1], name[kv[0]]))
    return dict(
        gal={int(k): {c: int(v) for c, v in r.items()} for k, r in w.iterrows()},
        classe={wk: {c: int((x["wk"].eq(wk) & x["classe"].eq(c)).sum()) for c in CLS} for wk in weeks},
        virus={wk: {v: int((x["wk"].eq(wk) & x["com_virus"] & x[f"v_{v}"]).sum()) for v in SRAG_V} for wk in weeks},
        idade={b: {s: int((f["faixa"].eq(b) & f["sexo"].eq(s)).sum()) for s in "FM"} for b in INFORME_BANDS},
        idade_fora=int((f["faixa"].eq("ign") | ~f["sexo"].isin(["F", "M"])).sum()),
        mun={c: int(n) for c, n in known.items()}, top10=[c for c, _ in order[:10]], nomes={c: name[c] for c in known.index})


def regions_series(tab: dict, S: dict) -> dict[str, dict]:
    """{health region: series for its six figures}, residents of the region's municipalities; tab = tables kept by compute()."""
    reg = regions()
    sr_of, name = dict(zip(reg["cod_mun_res"], reg["sr"])), dict(zip(reg["cod_mun_res"], reg["municipio"]))
    x, g = tab["x"], tab["gal"]
    xs, gs = x["mun"].map(sr_of), g["cod_mun"].map(sr_of)
    if xs.isna().any() or gs.isna().any():
        raise Parou("regiões de saúde: ficha ou amostra com município fora da lista")
    out = {}
    for r in sorted(reg["sr"].unique()):
        w = gal_weekly(g[gs.eq(r)], S["weeks"], vazia=True)
        out[r] = dict(regiao=r, weeks=S["weeks"], last4=S["last4"], municipios=sorted(c for c, s in sr_of.items() if s == r),
                      **figure_series(x[xs.eq(r)], w, S["weeks"], S["last4"], name))
    check_regions(S, out)
    return out


def check_regions(S: dict, R: dict) -> None:
    """The five regions must add up to the state in every series of the figures; otherwise the run stops."""
    ints = lambda d: {int(k): v for k, v in d.items()}
    bad = []
    for key in ("gal", "classe", "virus", "idade"):
        st = ints(S[key]) if key != "idade" else S[key]
        for row, cols in st.items():
            for c, v in cols.items():
                tot = sum((ints(r[key]) if key != "idade" else r[key])[row][c] for r in R.values())
                if tot != v:
                    bad.append(f"{key} {row} {c}")
    if sum(r["idade_fora"] for r in R.values()) != S["idade_fora"]:
        bad.append("idade_fora")
    mun = {}
    for r in R.values():
        mun.update(r["mun"])
    if mun != S["mun"]:
        bad.append("municípios")
    if bad:
        raise Parou(f"a soma das regiões de saúde não dá o estado em {len(bad)} valor(es) das figuras (primeiro: {bad[0]}); avise quem mantém o programa")


def compute(srag: pd.DataFrame, gal: pd.DataFrame, a, tab: dict | None = None) -> tuple[Numbers, dict]:
    """a: numero, ano, se, ate (corte do SIVEP), ate_gal (corte do GAL), sivep (nomes dos arquivos), regra.
    tab: when given, receives the case and sample tables (x, gal) for the regions' figures."""
    ate, ate_gal, weeks, reg = pd.Timestamp(a.ate), pd.Timestamp(a.ate_gal), week_list(a.ano, a.se), regions()
    last4 = weeks[-4:]
    per, four = f"SE {weeks[0] % 100} de {weeks[0] // 100} a SE {a.se} de {a.ano}", f"SE {last4[0] % 100} de {last4[0] // 100} a SE {last4[-1] % 100} de {last4[-1] // 100}"
    N = Numbers()
    gt = gal_table(gal, ate_gal)
    w = gal_weekly(gt, weeks)
    t = w.sum()
    samp = f"requisições com Estado de Residência = CE, Data da Liberação até {a.ate_gal}, semana de Data da Coleta de {per}, com Detectável ou Não Detectável em pelo menos um dos sete vírus"
    pos = samp.replace("com Detectável ou Não Detectável", "com Detectável")
    N.count("gal.amostras", t["amostras"], "E3", f"amostras analisadas, {per}", samp)
    N.count("gal.positivas", t["positivas"], "E3", f"amostras com algum vírus, {per}", pos)
    N.pct("gal.positividade", t["positivas"], t["amostras"], "E3", f"positividade para algum vírus, {per}", pos, samp)
    for v, col in VIRUSES.items():
        N.pct(f"gal.{v}", t[v], t["amostras"], "E3", f"positividade de {v}, {per}", f"entre as do denominador, {col} = Detectável", samp)
        for wk in last4:
            N.pct(f"gal.{v}_nas_positivas.{wk}", w.at[wk, v], w.at[wk, "positivas"], "E3", f"{v} entre as amostras positivas, SE {wk % 100} de {wk // 100}",
                  f"entre as do denominador, {col} = Detectável", pos.replace(per, f"SE {wk % 100} de {wk // 100}"))

    x = srag_table(srag, ate, weeks)
    base = (f"fichas de SRAG hospitalizado com DT_DIGITA até {a.ate}, SG_UF = CE e CO_MUN_RES começando por 23, sem duplicadas (mesma pessoa a menos de 30 dias, regra "
            "de duplicidade do Ministério da Saúde, descrita no LEIA-ME), semana de DT_SIN_PRI de {}")
    for lab, z, txt in (("srag", x, per), ("srag4", x[x["wk"].isin(last4)], four)):
        n, b = len(z), base.format(txt)
        N.count(f"{lab}.casos", n, "E1", f"casos de SRAG, {txt}", b)
        codes = {v: k for k, v in CLASSES.items()}
        for c in CLS:
            N.pct(f"{lab}.{c}", z["classe"].eq(c).sum(), n, "E1", f"casos de SRAG, {c}, {txt}", "entre as do denominador, CLASSI_FIN " + (f"= {codes[c]}" if c in codes else "vazio"), b)
        cv = z[z["com_virus"]]
        N.count(f"{lab}.com_virus", len(cv), "E20", f"casos de SRAG com algum vírus, {txt}", "entre estas, algum vírus por RT-PCR, antígeno ou CLASSI_FIN = 5: " + b)
        for v in SRAG_V:
            N.pct(f"{lab}.v_{v}", cv[f"v_{v}"].sum(), len(cv), "E20", f"{v} por RT-PCR entre os casos com algum vírus, {txt}",
                  "entre as do denominador, o vírus por RT-PCR (PCR_SARS2, PCR_VSR, PCR_RINO, PCR_ADENO ou PCR_METAP = 1; TP_FLU_PCR = 1 ou 2)", "algum vírus por RT-PCR, antígeno ou CLASSI_FIN = 5, entre: " + b)
    f, n4, b4 = x[x["wk"].isin(last4)], int(x["wk"].isin(last4).sum()), base.format(four)
    for b in INFORME_BANDS:
        N.pct(f"srag4.faixa.{SLUG[b]}", f["faixa"].eq(b).sum(), n4, "E1", f"casos de SRAG de {b}, {four}", f"entre as do denominador, idade de {b} (idade_anos; no primeiro ano, TP_IDADE e NU_IDADE_N)", b4)
    for s in "MF":
        N.pct(f"srag4.sexo.{s.lower()}", f["sexo"].eq(s).sum(), n4, "E1", f"casos de SRAG, sexo {s}, {four}", f"entre as do denominador, CS_SEXO = {s}", b4)
    mun = f["mun"].value_counts()
    known = mun[mun.index.isin(reg["cod_mun_res"])]
    if len(known) != len(mun):
        raise Parou(f"município de residência fora da lista: {sorted(set(mun.index) - set(known.index))}")
    name, sr = dict(zip(reg["cod_mun_res"], reg["municipio"])), dict(zip(reg["cod_mun_res"], reg["sr"]))
    order = sorted(known.items(), key=lambda kv: (-kv[1], name[kv[0]]))
    for code, n in order[:10]:
        N.count(f"srag4.mun.{code}", n, "E1", f"casos de SRAG de residentes em {name[code]}, {four}", b4 + f" E CO_MUN_RES = {code}")
    N.count("srag4.municipios", len(known), "E1", f"municípios com caso de SRAG, {four}", "valores distintos de CO_MUN_RES entre: " + b4)
    N.count("srag4.regioes", len({sr[c] for c in known.index}), "E1", f"regiões de saúde com caso de SRAG, {four}", "regiões de saúde distintas dos CO_MUN_RES entre: " + b4)

    fs = figure_series(x, w, weeks, last4, name)
    if fs["top10"] != [c for c, _ in order[:10]] or fs["mun"] != {c: int(n) for c, n in known.items()}:
        raise Parou("figuras: municípios das figuras diferentes dos números; avise quem mantém o programa")
    series = dict(numero=a.numero, ano=a.ano, se=a.se, ate=a.ate, ate_gal=a.ate_gal, regra=a.regra, weeks=weeks, last4=last4, sivep=a.sivep,
                  **fs, regioes_total=int(reg["sr"].nunique()), municipios_total=len(reg))
    if tab is not None:
        tab.update(x=x, gal=gt)
    return N, series
