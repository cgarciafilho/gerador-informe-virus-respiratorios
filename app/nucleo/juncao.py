"""Junção dos lotes do GAL (exportações de até 90 dias) numa tabela só.

Cada rodada do programa traz um ou mais lotes. Dentro da rodada os lotes são empilhados e as linhas idênticas saem. Entre
rodadas, a requisição que reaparece é trocada inteira pela versão da rodada mais nova; fica a linha antiga liberada antes
do início das liberações da rodada nova. A junção para, sem devolver tabela, quando uma requisição trocada perderia
resultado de vírus, quando mais de 1% das requisições de um período já guardado não voltam na exportação nova, ou quando
há três dias seguidos ou mais sem coleta dentro do período coberto.
"""
import pandas as pd

from .preparo import Parou

KEY, DATE, RELEASED = "gal_req_id", "Data da Coleta", "Data da Liberação"
RESULTS = ["Influenza A", "Influenza B", "Coronavírus SARS-CoV2", "Vírus Sincicial Respiratório", "Rinovírus", "Adenovírus",
           "Metapneumovírus", "Vírus sincicial respiratório A", "Vírus sincicial respiratório B"]
NEEDED = {DATE, RELEASED, "Estado de Residência", "IBGE Município de Residência", "Idade", "Tipo Idade", "Sexo", *RESULTS}
NEEDED_ROLES = {"pseudonimos_extra.gal_req_id"}
GAP_DAYS = 3          # dias seguidos sem coleta que param a junção
MAX_MISSING = 0.01    # parte das requisições de um período que pode faltar na exportação nova


def _day(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")


def lot_table(d: pd.DataFrame, rodada: str) -> pd.DataFrame:
    """Uma linha por arquivo de lote: contagens e período (1º ao 99º percentil da data da coleta)."""
    rows = []
    for name, g in d.groupby("_arquivo", sort=False):
        t, lib = _day(g[DATE]), _day(g[RELEASED])
        rows.append({"rodada": rodada, "lote": name, "linhas": len(g), "requisicoes": g[KEY].nunique(), "sem_data_coleta": int(t.isna().sum()),
                     "coleta_min": t.min(), "de": t.quantile(.01, "lower"), "ate": t.quantile(.99, "higher"), "coleta_max": t.max(),
                     "liberacao_min": lib.min(), "liberacao_max": lib.max()})
    return pd.DataFrame(rows)


def result_table(d: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por requisição; por vírus, o conjunto de resultados achados nas linhas dela, '' quando nenhum."""
    v = d[[KEY, *RESULTS]].melt(KEY, value_name="r").dropna(subset=["r"])
    v["r"] = v["r"].str.strip().str.casefold()
    s = v.drop_duplicates().sort_values("r").groupby([KEY, "variable"])["r"].agg("|".join).unstack()
    return s.reindex(index=pd.Index(d[KEY].dropna().unique()), columns=RESULTS).fillna("")


def merge(base: pd.DataFrame | None, new: pd.DataFrame, lots: pd.DataFrame, name: str, problems: list[str]) -> tuple[pd.DataFrame, dict]:
    info = {"rodada": name, "linhas_lidas": len(new)}
    cols = [c for c in new.columns if c != "_arquivo"]
    new = new.drop_duplicates(subset=cols, ignore_index=True)
    info["linhas_identicas_descartadas"] = info["linhas_lidas"] - len(new)
    info["requisicoes_na_rodada"] = new[KEY].nunique()
    if base is None:
        return new, {**info, "novas": info["requisicoes_na_rodada"], "trocadas": 0, "com_resultado_mudado": 0, "sumidas": 0}
    both = set(base[KEY]) & set(new[KEY])
    info["novas"], info["trocadas"] = info["requisicoes_na_rodada"] - len(both), len(both)
    start = lots["liberacao_min"].min()
    keep = ~base[KEY].isin(both) | (_day(base[RELEASED]) < start)
    info["linhas_antigas_mantidas_por_liberacao"] = int((keep & base[KEY].isin(both)).sum())
    merged = pd.concat([base[keep], new], ignore_index=True)
    old_r = result_table(base[base[KEY].isin(both)]).sort_index()
    new_r = result_table(merged[merged[KEY].isin(both)]).sort_index()
    info["com_resultado_mudado"] = int((old_r != new_r).any(axis=1).sum())
    lost = int(((old_r != "") & (new_r == "")).any(axis=1).sum())
    if lost:
        problems.append(f"rodada {name}: {lost} requisição(ões) trocada(s) perderiam resultado de vírus")
    gone, t = 0, _day(base[DATE])
    for r in lots.itertuples():
        inside = set(base.loc[t.between(r.de, r.ate), KEY])
        missing = inside - set(new[KEY])
        gone += len(missing)
        if inside and len(missing) / len(inside) > MAX_MISSING:
            problems.append(f"{r.lote}: {len(missing)} de {len(inside)} requisições do período já guardado não vieram")
    info["sumidas"] = gone
    return merged, info


def check_gaps(days: pd.Series, start, end, problems: list[str]) -> None:
    present, run = set(days.dropna().dt.normalize()), []
    for day in [*pd.date_range(start, end), None]:
        if day is not None and day not in present:
            run.append(day)
            continue
        if len(run) >= GAP_DAYS:
            problems.append(f"sem coleta de {run[0]:%d/%m/%Y} a {run[-1]:%d/%m/%Y} ({len(run)} dias)")
        run = []


def juntar(rodadas: list[tuple[str, pd.DataFrame]], aceitar: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, list[dict], list[str]]:
    """rodadas: (nome AAAA-MM-DD, linhas preparadas dos lotes da rodada), da mais antiga para a mais nova."""
    base, all_lots, history, problems = None, [], [], []
    for name, new in rodadas:
        if new[KEY].isna().any():
            problems.append(f"rodada {name}: {int(new[KEY].isna().sum())} linha(s) sem requisição")
        lots = lot_table(new, name)
        base, info = merge(base, new, lots, name, problems)
        all_lots.append(lots)
        history.append(info)
    lots = pd.concat(all_lots, ignore_index=True)
    check_gaps(_day(base[DATE]), lots["de"].min(), lots["ate"].max(), problems)
    if problems and not aceitar:
        raise Parou("GAL: a junção dos lotes parou:\n  - " + "\n  - ".join(problems))
    return base, lots, history, problems
