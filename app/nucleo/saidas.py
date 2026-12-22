"""Conferência das saídas de uma rodada: nenhuma pode levar dado de paciente.

As saídas são tabelas de contagem, e é essa forma que protege. Esta conferência é a segunda barreira: depois de gravar,
o programa abre o que gravou e procura
  (a) arquivo que ele não gravou na pasta da rodada;
  (b) sequência de 8 ou mais dígitos que não seja casa decimal (CPF, CNS, telefone, número de ficha ou de requisição),
      descontados os nomes dos arquivos de entrada;
  (c) qualquer valor de identificação lido nesta rodada: CPF, CNS, número de ficha, requisição e outros códigos com 8
      caracteres ou mais e algum dígito, e nome de paciente com 3 palavras ou mais (sem contar de, da, do, dos, das, e).
      O código só de dígitos é procurado também com pontuação no meio (123.456.789-01).
  (d) código de unidade sentinela lido nesta rodada, escrito como texto (chave, célula ou linha).
Se achar, quem chamou apaga as saídas e para. As mensagens dizem o tipo e a contagem, nunca o valor.
Das figuras, o SVG é lido por inteiro (textos e atributos); o PNG é imagem, desenhada do SVG já conferido, e não é lido.

Não é comparado por valor: nome de 1 ou 2 palavras, nome da mãe, endereço (o programa não os usa).
"""
import json
import re
from pathlib import Path

import pandas as pd

from . import leitura as dc

ESTADO = "Ceará"


def _areas() -> tuple[str, ...]:
    """Pastas das figuras: o estado e as regiões de saúde da lista do programa."""
    import csv
    with (Path(__file__).resolve().parent.parent / "tabelas" / "regioes_saude_ce.csv").open(encoding="utf-8", newline="") as fh:
        return (ESTADO,) + tuple(sorted({r["sr"] for r in csv.DictReader(fh)}))


AREAS = _areas()
FIGURAS_DE = {a: tuple(f"figuras/{a}/figura_{n}.{ext}" for n in range(1, 7) for ext in ("png", "svg")) for a in AREAS}
FIGURAS = FIGURAS_DE[ESTADO]                                 # as do estado
PREVISTOS = tuple(sorted(("numeros.json", "registro.txt", "series.json", "series_regioes.json", "tabelas_auxiliares.json", "tabelas_do_informe.xlsx")
                         + sum(FIGURAS_DE.values(), ())))
PASTAS = tuple(sorted({"figuras"} | {f"figuras/{a}" for a in AREAS}))
SENTINELA = "Sentinela"                                      # pasta das figuras da sentinela, só quando a rodada a recebe
FIGURAS_SENTINELA = tuple(f"figuras/{SENTINELA}/{n}.{ext}" for n in ("semanas", "calendario", "mapa") for ext in ("png", "svg"))


def previstos(sentinela: bool) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(arquivos, pastas) que a rodada grava: com figuras da sentinela ou sem elas."""
    if not sentinela:
        return PREVISTOS, PASTAS
    return tuple(sorted(PREVISTOS + FIGURAS_SENTINELA)), tuple(sorted(PASTAS + (f"figuras/{SENTINELA}",)))
# atributos de desenho do SVG (coordenadas): entram na busca de número longo e de nome, não na busca "com pontuação no meio"
_GEOMETRIA = {"d", "points", "transform", "viewBox"}
MIN_DIGITOS = 8
MIN_CODIGO = 8
MIN_PALAVRAS_NOME = 3
# 8 ou mais dígitos seguidos que não são a parte decimal de um número (não vêm logo depois de "dígito + ponto ou vírgula")
_SEQUENCIA = re.compile(r"(?<!\d)(?<!\d[.,])\d{%d,}" % MIN_DIGITOS)
_PALAVRA = re.compile(r"[0-9A-Z]+")
_SEPARADOR = re.compile(r"(?<=\d)[ .\-/](?=\d)")          # pontuação entre dois dígitos: 123.456.789-01, 898 0012 3456 7890
_DIGITOS = re.compile(r"\d{%d,}" % MIN_CODIGO)
_COLUNAS_NOME = {"pessoa_id_nns"}
_COLUNAS_FORA = {"pessoa_id", "pessoa_id_regra"}          # pessoa_id repete CPF, CNS ou nome; a regra é um rótulo


def _nome(v) -> str:
    """Mesma forma do nome usado para reconhecer a mesma pessoa: maiúsculas, sem acento, sem pontuação, sem partículas."""
    t = re.sub(r"[^A-Z ]+", " ", dc.sem_acento(str(v)).upper())
    return " ".join(x for x in t.split() if x not in dc.PARTICULAS)


def _codigo(v) -> str:
    return dc.sem_acento(str(v)).upper().strip()


def identificadores(tabelas: list[pd.DataFrame]) -> tuple[set[str], set[str]]:
    """Códigos e nomes de paciente presentes nas tabelas lidas (só em memória), na forma em que são comparados."""
    codigos, nomes = set(), set()
    for df in tabelas:
        for col in df.columns:
            if col in _COLUNAS_FORA or not (col.endswith("_id") or col.startswith("pessoa_id_")):
                continue
            valores = df[col].dropna().astype(str).unique()
            if col in _COLUNAS_NOME:
                for v in valores:
                    n = _nome(v.split("|")[0])
                    if len(n.split()) >= MIN_PALAVRAS_NOME:
                        nomes.add(n)
            else:
                for v in valores:
                    for parte in v.split("|"):
                        c = _codigo(parte)
                        if len(c) >= MIN_CODIGO and any(ch.isdigit() for ch in c):
                            codigos.add(c)
    return codigos, nomes


def _unidades(destino: Path) -> tuple[list[tuple[str, str]], list[tuple[str, int]], list[str], list[tuple[str, str]]]:
    """Tudo o que está escrito nas saídas: textos (chaves, células, linhas, textos e atributos dos SVG), números inteiros e,
    à parte, as coordenadas de desenho dos SVG, com o arquivo de origem. O PNG é imagem: só se confere que é um PNG."""
    textos, inteiros, ilegiveis, geometria = [], [], [], []

    def valor(arq: str, v) -> None:
        if v is None or isinstance(v, bool):
            return
        if isinstance(v, int):
            inteiros.append((arq, v))
        elif isinstance(v, float):
            if v.is_integer():
                inteiros.append((arq, int(v)))
        else:
            textos.append((arq, str(v)))

    def anda(arq: str, v) -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                textos.append((arq, str(k)))
                anda(arq, x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                anda(arq, x)
        else:
            valor(arq, v)

    for rel in previstos(True)[0]:                     # o que não foi gravado é pulado
        p = destino / rel
        if not p.is_file():
            continue
        try:
            if p.suffix == ".json":
                anda(rel, json.loads(p.read_text(encoding="utf-8")))
            elif p.suffix == ".txt":
                textos += [(rel, linha) for linha in p.read_text(encoding="utf-8").splitlines()]
            elif p.suffix == ".svg":
                import xml.etree.ElementTree as ET
                for el in ET.fromstring(p.read_text(encoding="utf-8")).iter():
                    for parte in (el.text, el.tail):
                        if parte and parte.strip():
                            textos.append((rel, parte))
                    for k, v in el.attrib.items():
                        (geometria if k in _GEOMETRIA else textos).append((rel, v))
            elif p.suffix == ".png":
                if p.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
                    ilegiveis.append(rel)
            else:
                from openpyxl import load_workbook
                wb = load_workbook(p, read_only=True)
                for ws in wb.worksheets:
                    textos.append((rel, ws.title))
                    for linha in ws.iter_rows(values_only=True):
                        for c in linha:
                            valor(rel, c)
                wb.close()
        except Exception:                                  # saída que não abre não pode ser dada como conferida
            ilegiveis.append(rel)
    return textos, inteiros, ilegiveis, geometria


def conferir(destino: Path, codigos: set[str], nomes: set[str], arquivos_de_entrada: set[str], nomes_permitidos: set[str] = frozenset(),
             unidades: set[str] = frozenset(), sentinela: bool = False) -> list[str]:
    """Lista de problemas (tipo e contagem); vazia quando as saídas podem ficar. sentinela: a rodada gravou as figuras da sentinela."""
    problemas = []
    arquivos, pastas = previstos(sentinela)
    alheios = sorted(r for p in destino.rglob("*") if (r := p.relative_to(destino).as_posix()) not in arquivos + pastas)
    if alheios:
        problemas.append(f"arquivo ou pasta que o programa não gravou na pasta da rodada: {len(alheios)}")
    faltam = [n for n in arquivos if not (destino / n).is_file()]
    if faltam:
        problemas.append(f"saída prevista que não foi gravada: {', '.join(faltam)}")
    textos, inteiros, ilegiveis, geometria = _unidades(destino)
    if ilegiveis:
        problemas.append(f"saída que não abre para a conferência: {', '.join(ilegiveis)}")

    # (b) sequências longas de dígitos
    onde: dict[str, int] = {}
    for arq, n in inteiros:
        if len(str(abs(n))) >= MIN_DIGITOS:
            onde[arq] = onde.get(arq, 0) + 1
    entradas = sorted(arquivos_de_entrada, key=len, reverse=True)
    for arq, t in textos + geometria:
        for nome in entradas:
            t = t.replace(nome, " ")
        k = len(_SEQUENCIA.findall(t))
        if k:
            onde[arq] = onde.get(arq, 0) + k
    if onde:
        problemas.append(f"sequência de {MIN_DIGITOS} ou mais dígitos: " + ", ".join(f"{k} em {a}" for a, k in sorted(onde.items())))

    # (c) valores de identificação lidos nesta rodada
    tudo = [t for _, t in textos] + [str(abs(n)) for _, n in inteiros]
    juntos = {d for t in tudo for d in _DIGITOS.findall(_SEPARADOR.sub("", t))}
    tudo += [t for _, t in geometria]
    como_codigo = "\n".join(_codigo(t) for t in tudo)
    palavras = set(_PALAVRA.findall(como_codigo))
    n_cod = sum(1 for c in codigos if c in juntos or ((ps := _PALAVRA.findall(c)) and all(p in palavras for p in ps) and c in como_codigo))
    if n_cod:
        problemas.append(f"código de identificação lido nesta rodada (CPF, CNS, ficha ou requisição): {n_cod}")
    como_nome = "\n".join(f" {_nome(t)} " for t in tudo)
    palavras = set(como_nome.split())
    n_nome = sum(1 for n in nomes if n not in nomes_permitidos and all(p in palavras for p in n.split()) and f" {n} " in como_nome)
    if n_nome:
        problemas.append(f"nome de paciente lido nesta rodada: {n_nome}")

    # (d) código de unidade sentinela lido nesta rodada: a unidade só pode sair pelo município e pela letra
    if unidades:
        soltos = set()
        for _, t in textos:
            for nome in entradas:
                t = t.replace(nome, " ")
            soltos.update(re.findall(r"\d+", t))
        n_uni = sum(1 for u in unidades if u in soltos)
        if n_uni:
            problemas.append(f"código de unidade sentinela lido nesta rodada: {n_uni}")
    return problemas


def apagar(destino: Path) -> None:
    """Apaga o que o programa gravou nesta rodada (e a pasta, se ficar vazia). Arquivo alheio não é tocado."""
    arquivos, pastas = previstos(True)
    for n in arquivos:
        (destino / n).unlink(missing_ok=True)
    for d in sorted(pastas, key=len, reverse=True) + [""]:
        try:
            (destino / d).rmdir()
        except OSError:
            pass
