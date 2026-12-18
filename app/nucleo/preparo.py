"""Preparo das exportações em memória: das colunas como saem do SIVEP-Gripe e do GAL para a tabela que o cálculo usa.

Cria, sem gravar nada, as colunas de mesma pessoa (CPF, CNS, nome + nascimento + sexo normalizados), de ficha, de
requisição e a idade em anos, e mantém só as colunas listadas na especificação de cada sistema (spec/<sistema>.toml).
"""
from __future__ import annotations

import tomllib
from pathlib import Path

import pandas as pd

from . import leitura as dc
from .calculo import Parou

SPEC = Path(__file__).resolve().parent / "spec"
GERADAS = ['registro_id', 'pessoa_id', 'pessoa_id_regra', 'pessoa_id_cpf', 'pessoa_id_cns', 'pessoa_id_nns', 'idade_anos', 'idade_anos_data_ref', 'ano_nasc']


def _id(s: pd.Series) -> pd.Series:
    """Identificador em memória: o próprio valor normalizado, ausente quando não há valor."""
    return s.astype("object").where(s.notna(), pd.NA)


def carregar_spec(sistema: str) -> dict:
    spec = tomllib.loads((SPEC / f"{sistema}.toml").read_text(encoding="utf-8"))
    spec.pop("categorias_liberadas", None)      # texto livre não é usado pelo informe
    return spec


def colunas_saida(spec: dict) -> list[str]:
    return GERADAS + list(spec.get("pseudonimos_extra", {}).keys()) + list(spec.get("manter", []))


def _primeira(mapa: dict[str, str], candidatos: list[str]) -> str | None:
    for c in candidatos:
        k = dc.chave_coluna(c)
        if k in mapa:
            return mapa[k]
    return None


class Processador:
    def __init__(self, spec: dict, estrito: bool = False):
        self.spec, self.estrito = spec, estrito
        self.ident = spec.get("identificacao", {})
        self.formatos = spec.get("formatos_data", ["%d/%m/%Y", "%Y-%m-%d"])
        self.extras = spec.get("pseudonimos_extra", {})
        self.manter = spec.get("manter", [])
        self.colunas_data = spec.get("colunas_data", [])
        fora = [c for c in self.colunas_data if c not in self.manter]
        if fora:
            raise ValueError(f"colunas_data fora da allowlist: {fora}")
        self.datas_invalidas = {c: 0 for c in self.colunas_data}
        self.saida_cols = colunas_saida(spec)
        self.cont: dict[str, int] = {k: 0 for k in (
            "linhas", "cpf_preenchido", "cpf_invalido", "cns_preenchido", "cns_invalido", "nome_preenchido",
            "nome_caracteres_suspeitos", "nasc_preenchida", "nasc_invalida", "sexo_preenchido", "sexo_nao_mapeado",
            "data_ref_invalida", "idade_calculada", "idade_sem_data_ref", "idade_negativa", "idade_acima_130",
            "nns_incompleto", "registro_id_vazio")}
        self.regra = {"cpf": 0, "cns": 0, "nome_nasc_sexo": 0, "ausente": 0}
        self.extras_preenchidos = {k: 0 for k in self.extras}
        self.cat_saida = spec.get("_cat_saida", {})
        self.liberados = spec.get("_liberados", {})
        self.cat_cont = {k: {"preenchidos": 0, "liberados": 0} for k in self.cat_saida}

    def resolver(self, colunas: list[str]) -> dict:
        mapa: dict[str, str] = {}
        colisoes = []
        for c in colunas:
            k = dc.chave_coluna(c)
            if k in mapa:
                colisoes.append(c)
            else:
                mapa[k] = c
        r = {"mapa": mapa, "colisoes": colisoes}
        for papel in ("cpf", "cns", "nome", "data_nascimento", "sexo"):
            r[papel] = _primeira(mapa, self.ident.get(papel, []))
        r["data_ref"] = [(c, mapa[dc.chave_coluna(c)]) for c in self.ident.get("data_referencia_idade", [])
                         if dc.chave_coluna(c) in mapa]
        r["registro"] = [_primeira(mapa, cands) for cands in self.ident.get("registro", [])]
        r["extras"] = {k: _primeira(mapa, v.get("colunas", [])) for k, v in self.extras.items()}
        r["manter"] = {c: mapa.get(dc.chave_coluna(c)) for c in self.manter}
        r["categorias"] = {k: mapa.get(dc.chave_coluna(c)) for k, c in self.cat_saida.items()}
        usadas = {v for v in r["manter"].values() if v}
        r["descartadas"] = [c for c in colunas if c not in usadas]
        r["ausentes"] = [c for c, v in r["manter"].items() if v is None]
        r["papeis_ausentes"] = [p for p in ("cpf", "cns", "nome", "data_nascimento", "sexo") if r[p] is None]
        if not r["data_ref"]:
            r["papeis_ausentes"].append("data_referencia_idade")
        if not r["registro"] or any(x is None for x in r["registro"]):
            r["papeis_ausentes"].append("registro")
        r["papeis_ausentes"] += [f"pseudonimos_extra.{k}" for k, v in r["extras"].items() if v is None]
        r["papeis_ausentes"] += [f"categorias_liberadas.{k}" for k, v in r["categorias"].items() if v is None]
        return r

    def bloco(self, df: pd.DataFrame, r: dict) -> pd.DataFrame:
        n = len(df)
        idx = df.index
        vazio = pd.Series(pd.NA, index=idx, dtype="object")
        c = self.cont
        c["linhas"] += n
        out = pd.DataFrame(index=idx)

        # --- CPF, CNS
        cpf = vazio.copy()
        if r["cpf"]:
            dc.etapa("normalizar CPF", r["cpf"])
            cpf, pre, inv = dc.normaliza_cpf(df[r["cpf"]])
            c["cpf_preenchido"] += pre
            c["cpf_invalido"] += inv
        cns = vazio.copy()
        if r["cns"]:
            dc.etapa("normalizar CNS", r["cns"])
            cns, pre, inv = dc.normaliza_cns(df[r["cns"]], bool(self.ident.get("validar_digito_cns", True)))
            c["cns_preenchido"] += pre
            c["cns_invalido"] += inv

        # --- name, birth date, sex
        nome = vazio.copy()
        if r["nome"]:
            dc.etapa("normalizar nome", r["nome"])
            bruto = df[r["nome"]]
            c["nome_preenchido"] += int(bruto.notna().sum())
            c["nome_caracteres_suspeitos"] += int(bruto.dropna().astype(str).str.contains(r"[\x80-\x9f�]").sum())
            nome = dc.normaliza_nome(bruto)
        nasc = pd.Series(pd.NaT, index=idx, dtype="datetime64[ns]")
        if r["data_nascimento"]:
            dc.etapa("converter data de nascimento", r["data_nascimento"])
            s = df[r["data_nascimento"]]
            c["nasc_preenchida"] += int(s.notna().sum())
            nasc, inv = dc.parse_datas(s, self.formatos, estrito=self.estrito)
            c["nasc_invalida"] += inv
        sexo = vazio.copy()
        if r["sexo"]:
            dc.etapa("normalizar sexo", r["sexo"])
            s = df[r["sexo"]]
            sexo = dc.normaliza_sexo(s, self.spec.get("sexo_mapa", {}))
            c["sexo_preenchido"] += int(s.notna().sum())
            c["sexo_nao_mapeado"] += int((s.notna() & sexo.isna()).sum())

        # --- reference date and age
        ref = pd.Series(pd.NaT, index=idx, dtype="datetime64[ns]")
        ref_nome = vazio.copy()
        for canon, col in r["data_ref"]:
            dc.etapa("converter data de referencia da idade", col)
            d, inv = dc.parse_datas(df[col], self.formatos, estrito=self.estrito)
            c["data_ref_invalida"] += inv
            m = ref.isna() & d.notna()
            ref[m] = d[m]
            ref_nome[m] = canon
        dc.etapa("calcular idade")
        idade = pd.Series(pd.NA, index=idx, dtype="Int64")
        tem = nasc.notna() & ref.notna()
        if tem.any():
            idade[tem] = dc.idade_anos(nasc[tem], ref[tem])
        neg = idade.notna() & (idade < 0)
        velho = idade.notna() & (idade > 130)
        c["idade_negativa"] += int(neg.sum())
        c["idade_acima_130"] += int(velho.sum())
        idade = idade.mask(neg | velho)
        c["idade_calculada"] += int(idade.notna().sum())
        c["idade_sem_data_ref"] += int((nasc.notna() & ref.isna()).sum())
        ref_nome = ref_nome.where(idade.notna(), pd.NA)

        # --- pseudonyms
        dc.etapa("calcular pseudonimos")
        nasc_txt = nasc.dt.strftime("%Y-%m-%d").astype("object").where(nasc.notna(), pd.NA)
        ok_nns = nome.notna() & nasc_txt.notna() & sexo.notna()
        nns = vazio.copy()
        if ok_nns.any():
            nns[ok_nns] = nome[ok_nns].astype(str) + "|" + nasc_txt[ok_nns].astype(str) + "|" + sexo[ok_nns].astype(str)
        algum = nome.notna() | nasc_txt.notna()
        c["nns_incompleto"] += int((algum & ~ok_nns).sum())
        p_cpf = _id(cpf)
        p_cns = _id(cns)
        p_nns = _id(nns)
        pessoa = p_cpf.where(p_cpf.notna(), p_cns)
        pessoa = pessoa.where(pessoa.notna(), p_nns)
        regra = pd.Series("ausente", index=idx, dtype="object")
        regra[p_nns.notna()] = "nome_nasc_sexo"
        regra[p_cns.notna()] = "cns"
        regra[p_cpf.notna()] = "cpf"
        for k in self.regra:
            self.regra[k] += int((regra == k).sum())

        # --- record id
        dc.etapa("calcular registro_id")
        reg = vazio.copy()
        if r["registro"] and all(r["registro"]):
            partes = [dc.normaliza_codigo(df[col]) for col in r["registro"]]
            completo = pd.concat(partes, axis=1).notna().all(axis=1)
            if completo.any():
                junto = partes[0][completo].astype(str)
                for p in partes[1:]:
                    junto = junto + "|" + p[completo].astype(str)
                reg[completo] = _id(junto)
        c["registro_id_vazio"] += int(reg.isna().sum())

        out["registro_id"] = reg
        out["pessoa_id"] = pessoa
        out["pessoa_id_regra"] = regra
        out["pessoa_id_cpf"] = p_cpf
        out["pessoa_id_cns"] = p_cns
        out["pessoa_id_nns"] = p_nns
        out["idade_anos"] = idade
        out["idade_anos_data_ref"] = ref_nome
        out["ano_nasc"] = nasc.dt.year.astype("Int64").where(nasc.notna(), pd.NA)

        for k, col in r["extras"].items():
            dc.etapa("calcular pseudonimo extra", col)
            if col:
                v = _id(dc.normaliza_codigo(df[col]))
                self.extras_preenchidos[k] += int(v.notna().sum())
                out[k] = v
            else:
                out[k] = vazio

        for k, col in r["categorias"].items():
            dc.etapa("aplicar categorias liberadas", col)
            if col:
                texto = df[col].map(dc.normaliza_texto_livre, na_action="ignore")
                texto = texto.where(texto.fillna("").ne(""))
                v = texto.map(self.liberados.get(dc.chave_coluna(self.cat_saida[k]), {}), na_action="ignore")
                self.cat_cont[k]["preenchidos"] += int(texto.notna().sum())
                self.cat_cont[k]["liberados"] += int(v.notna().sum())
                out[k] = v.astype("object").where(v.notna(), pd.NA)
            else:
                out[k] = vazio

        dc.etapa("selecionar colunas da allowlist")
        for canon, col in r["manter"].items():
            out[canon] = df[col].astype("object") if col else vazio
        for canon in self.colunas_data:          # spec colunas_data: dates leave as AAAA-MM-DD (any input format)
            col = r["manter"].get(canon)
            if not col:
                continue
            dc.etapa("normalizar datas", col)
            d, inv = dc.parse_datas(df[col], self.formatos, estrito=self.estrito)
            self.datas_invalidas[canon] += inv
            out[canon] = d.dt.strftime("%Y-%m-%d").astype("object").where(d.notna(), pd.NA)
        return out[self.saida_cols]


def preparar(arquivos: list[Path], sistema: str, exigidas: set[str], papeis: set[str]) -> tuple[pd.DataFrame, list[dict]]:
    """Lê os arquivos na ordem dada e devolve uma tabela só, mais o resumo de cada arquivo (nome, linhas, colunas)."""
    spec = carregar_spec(sistema)
    proc = Processador(spec)
    partes, resumo = [], []
    for arq in arquivos:
        arq = Path(arq)
        if not arq.is_file():
            raise Parou(f"arquivo não encontrado: {arq.name}")
        try:
            info, blocos = dc.ler_em_blocos(arq)
        except ValueError:
            raise Parou(f"{arq.name}: formato não aceito (use .dbf, .csv ou .xlsx)") from None
        r = proc.resolver(info.colunas)
        faltam = sorted(exigidas & set(r["ausentes"])) + sorted(papeis & set(r["papeis_ausentes"]))
        if faltam:
            raise Parou(f"{arq.name}: faltam colunas que o informe usa: {', '.join(faltam)}")
        n = 0
        for df in blocos:
            partes.append(proc.bloco(df, r).assign(_arquivo=arq.name))
            n += len(df)
        resumo.append({"arquivo": arq.name, "linhas": n, "colunas_na_entrada": len(info.colunas),
                       "colunas_previstas_ausentes": len(r["ausentes"])})
    if not partes:
        raise Parou(f"nenhuma linha lida ({sistema})")
    return pd.concat(partes, ignore_index=True), resumo
