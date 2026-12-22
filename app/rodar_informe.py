"""Rodada do informe de vírus respiratórios: lê as exportações, calcula e grava números e séries.

Uso:
    python rodar_informe.py --numero 30 --ano 2026 --se 49 --ate 2026-12-16 --ate-gal 2026-12-15 \
        --srag SRAG_2025.dbf SRAG_2026.dbf --gal lote1.csv lote2.csv [--pasta PASTA] [--rodada AAAA-MM-DD]
        [--srag-anteriores SRAG_2023.dbf SRAG_2024.dbf] [--sentinela SG_2026.dbf]

--ate é a última data de digitação aceita no SIVEP-Gripe; --ate-gal, a última data de liberação aceita no GAL (sem ela,
vale --ate). Os lotes do GAL dados em --gal são guardados em PASTA/acumulado/gal/<rodada>/ e juntados aos das rodadas
anteriores; sem --gal, vale só o que já está guardado. As saídas vão para PASTA/saida/informe_<numero>_<rodada>/ (ou para a
pasta dada em --saida): números, séries, planilha, registro e as seis figuras (SVG e PNG). Só têm contagens: nenhuma linha de
paciente é gravada. Depois de gravar, o programa confere as
próprias saídas (nucleo/saidas.py): se achar número longo ou qualquer CPF, CNS, número de ficha, requisição ou nome lido
nesta rodada, apaga as saídas e para. A pasta acumulado/ guarda cópias das exportações do GAL como vieram, com dados de
pacientes: ela fica na máquina da equipe e não se compartilha.
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
import warnings
from pathlib import Path

import pandas as pd

from nucleo import calculo, complemento, figuras, figuras_sentinela, imagem, juncao, planilha, preparo, saidas
from nucleo.calculo import Parou

warnings.simplefilter("ignore", pd.errors.PerformanceWarning)
VERSAO = "0.6.0"
ALTURA_SENTINELA = {"semanas": 430, "mapa": 1120}    # o calendário cresce com o número de unidades: 88 + 70 por unidade
ALTURAS = {1: 403, 2: 403, 3: 299, 4: 299, 5: 427, 6: 495}     # altura de cada figura em px (largura 1000; Figura 5, 690)
SRAG_COLUNAS = {"DT_SIN_PRI", "DT_NOTIFIC", "DT_DIGITA", "SG_UF", "CO_MUN_RES", "CLASSI_FIN", "CS_SEXO", "NU_IDADE_N", "TP_IDADE",
                "PCR_SARS2", "AN_SARS2", "PCR_FLUASU", "TP_FLU_PCR", "TP_FLU_AN", "PCR_FLUBLI", "PCR_VSR", "AN_VSR", "PCR_RINO",
                "PCR_ADENO", "AN_ADENO", "PCR_METAP", "PCR_PARA1", "PCR_PARA2", "PCR_PARA3", "PCR_PARA4", "AN_PARA1", "AN_PARA2",
                "AN_PARA3", "PCR_BOCA", "PCR_OUTRO", "AN_OUTRO"}
SRAG_COLUNAS |= complemento.SRAG_COLUNAS
SRAG_PAPEIS = {"cpf", "cns", "nome", "data_nascimento", "sexo", "registro"}
RODADA = r"\d{4}-\d{2}-\d{2}[a-z]?"
PASTA = Path(__file__).resolve().parent.parent / "trabalho"    # ao lado de app/: lotes do GAL guardados e saídas


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def guardar_lotes(novos: list[Path], acumulado: Path, rodada: str) -> list[str]:
    """Copia os lotes novos para acumulado/<rodada>/; lote já guardado (mesmo conteúdo) não entra de novo."""
    notas = []
    antigos = {sha256(p): p for p in sorted(acumulado.glob("*/*")) if p.is_file()}
    for p in novos:
        if not p.is_file():
            raise Parou(f"arquivo não encontrado: {p.name}")
        h = sha256(p)
        if h in antigos:
            notas.append(f"lote {p.name}: já estava guardado em {antigos[h].parent.name}; não entrou de novo")
            continue
        destino = acumulado / rodada / p.name
        if destino.exists():
            raise Parou(f"já existe outro lote com o nome {p.name} na rodada {rodada}; renomeie o arquivo novo")
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, destino)
        antigos[h] = destino
    return notas


def ler_gal(acumulado: Path) -> list[tuple[str, pd.DataFrame, list[dict]]]:
    rodadas = []
    for pasta in sorted(p for p in acumulado.glob("*") if p.is_dir()):
        if not re.fullmatch(RODADA, pasta.name):
            raise Parou(f"pasta de rodada do GAL fora do padrão AAAA-MM-DD: {pasta.name}")
        arquivos = sorted(p for p in pasta.iterdir() if p.is_file())
        if arquivos:
            d, resumo = preparo.preparar(arquivos, "gal", juncao.NEEDED, juncao.NEEDED_ROLES)
            rodadas.append((pasta.name, d, resumo))
    if not rodadas:
        raise Parou("nenhum lote do GAL: informe os arquivos em --gal")
    return rodadas


def ler_srag(arquivos: list[Path]) -> tuple[pd.DataFrame, list[dict]]:
    """Fichas das exportações, do ano mais antigo para o mais novo (a ordem dos arquivos na linha de comando não importa)."""
    partes = []
    for p in arquivos:
        d, resumo = preparo.preparar([p], "sivep_srag", SRAG_COLUNAS, SRAG_PAPEIS)
        ano = calculo.parse_dates(d["DT_SIN_PRI"], calculo.FORMATOS_DATA).dt.year.mode()
        partes.append((int(ano.iloc[0]) if len(ano) else 0, p.name, d, resumo[0]))
    partes.sort(key=lambda x: (x[0], x[1]))
    return pd.concat([x[2] for x in partes], ignore_index=True), [dict(x[3], ano_mais_frequente=x[0]) for x in partes]


def sem_codigo_interno(numeros: dict) -> dict:
    """Os números como vão para as saídas: sem o código de trabalho de quem escreveu a regra (campo est), que não diz nada a quem lê."""
    return {k: {c: v for c, v in n.items() if c != "est"} for k, n in numeros.items()}


def rodar(a) -> Path:
    base = Path(a.pasta)
    acumulado = base / "acumulado" / "gal"
    notas = guardar_lotes([Path(p) for p in a.gal], acumulado, a.rodada)
    rodadas = ler_gal(acumulado)
    gal, lotes, historico, _ = juncao.juntar([(n, d) for n, d, _ in rodadas])
    srag, resumo_srag = ler_srag([Path(p) for p in a.srag])
    anteriores, resumo_ant = ler_srag([Path(p) for p in a.srag_anteriores]) if a.srag_anteriores else (None, [])
    sg, resumo_sg = (preparo.preparar([Path(p) for p in a.sentinela], "sivep_sg", complemento.SG_COLUNAS, {"registro"})
                     if a.sentinela else (None, []))
    lidas = [srag] + [t for t in (anteriores, sg) if t is not None] + [d for _, d, _ in rodadas]
    codigos, nomes = saidas.identificadores(lidas)
    unidades = set(complemento.code(sg["COD_UNID"])) - {""} if sg is not None else set()
    entradas = {Path(p).name for p in a.srag + a.srag_anteriores + a.sentinela} | {p.name for p in acumulado.glob("*/*")}
    a.sivep = [r["arquivo"] for r in resumo_srag]
    a.regra = "informe"
    if min(pd.Timestamp(a.ate), pd.Timestamp(a.ate_gal)) < calculo.week_start(a.ano, a.se) + pd.Timedelta(days=6):
        raise Parou(f"a data de corte ({a.ate}; GAL {a.ate_gal}) é anterior ao fim da SE {a.se} de {a.ano}")
    tab = {}
    numeros, series = calculo.compute(srag, gal, a, tab)
    numeros = sem_codigo_interno(numeros)
    series = json.loads(json.dumps(series))
    regioes = json.loads(json.dumps(calculo.regions_series(tab, series)))        # soma das regiões = estado, conferida lá
    del tab
    S = dict(series, primeiro_ano=min(r["ano_mais_frequente"] for r in resumo_srag),
             anos_desde=min(r["ano_mais_frequente"] for r in resumo_srag + resumo_ant))
    aux = json.loads(json.dumps(complemento.compute(srag, anteriores, gal, sg, [r["arquivo"] for r in resumo_sg], S, a.numero)))
    aux["numeros"] = sem_codigo_interno(aux["numeros"])
    desenhos = {saidas.ESTADO: figuras.desenhar(series, ALTURAS)}     # tudo em memória antes de gravar qualquer saída
    desenhos.update({r: figuras.desenhar(S_r, ALTURAS, regiao=r) for r, S_r in regioes.items()})
    if set(desenhos) != set(saidas.AREAS):
        raise Parou("regiões de saúde do cálculo diferentes das pastas de figuras; avise quem mantém o programa")
    imagens = {r: {n: imagem.png(svg) for n, svg in d.items()} for r, d in desenhos.items()}
    U = aux["sentinela_unidades"]
    com_sentinela = bool(U)                          # figuras da sentinela só quando há unidade com ficha no ano (D140)
    desenhos_sg = {}
    if com_sentinela:
        reg = calculo.regions()
        desenhos_sg = {"semanas": figuras_sentinela.semanas({int(k): v for k, v in aux["tabelas"]["sentinela"]["semanas"].items()}, ALTURA_SENTINELA["semanas"]),
                       "calendario": figuras_sentinela.calendario(U, a.se, 88 + 70 * len(U)),
                       "mapa": figuras_sentinela.mapa(U, dict(zip(reg["municipio"], reg["cod_mun_res"])), dict(zip(reg["cod_mun_res"], reg["sr"])),
                                                      a.se, ALTURA_SENTINELA["mapa"])}
    imagens_sg = {n: imagem.png(v) for n, v in desenhos_sg.items()}
    destino = (Path(a.saida) if a.saida else base / "saida") / f"informe_{a.numero}_{a.rodada}"
    destino.mkdir(parents=True, exist_ok=True)
    linhas = [f"Informe nº {a.numero}, SE {a.se} de {a.ano}. Programa {VERSAO}. Rodada {a.rodada}.",
              f"Corte do SIVEP-Gripe (digitação): {a.ate}. Corte do GAL (liberação): {a.ate_gal}.", "", "SIVEP-Gripe, SRAG hospitalizado:"]
    linhas += [f"  {r['arquivo']}: {r['linhas']} fichas, {r['colunas_na_entrada']} colunas, ano mais frequente {r['ano_mais_frequente']}" for r in resumo_srag]
    linhas += ["", "GAL, lotes guardados:"]
    linhas += [f"  rodada {r.rodada}, {r.lote}: {r.linhas} linhas, {r.requisicoes} requisições, coleta de {r.coleta_min:%d/%m/%Y} a {r.coleta_max:%d/%m/%Y}, "
               f"liberação até {r.liberacao_max:%d/%m/%Y}" for r in lotes.itertuples()]
    linhas += ["  " + "; ".join(f"{k} {v}" for k, v in h.items()) for h in historico] + ["  " + n for n in notas]
    linhas += ["", "Resultado:"] + [f"  {numeros[k]['o_que']}: {numeros[k]['texto']}" for k in ("gal.amostras", "gal.positivas", "srag.casos", "srag4.casos")]
    linhas += [f"  fichas das quatro semanas sem sexo ou idade: {series['idade_fora']}"]
    linhas += [f"  figuras também por região de saúde ({len(regioes)}: {', '.join(regioes)}), pelo município de residência; a soma das regiões "
               "confere com o estado em todas as séries das figuras"]
    linhas += ["", "Tabelas auxiliares:"]
    linhas += [f"  SRAG de anos anteriores, {r['arquivo']}: {r['linhas']} fichas, ano mais frequente {r['ano_mais_frequente']}" for r in resumo_ant] or \
              ["  sem exportações de SRAG de anos anteriores (--srag-anteriores): a tabela de casos por ano só tem os anos dos arquivos do período"]
    linhas += [f"  sentinela, {r['arquivo']}: {r['linhas']} fichas de síndrome gripal" for r in resumo_sg]
    linhas += [f"  sentinela: {aux['tabelas']['sentinela']['unidades']} unidades com ficha em {a.ano}, pelo município e, quando há mais de uma, por letra"
               + ("; figuras em figuras\\Sentinela (semanas, calendário e mapa)" if com_sentinela else "; nenhuma unidade com ficha no ano: sem figuras")] if sg is not None else \
              ["  sem exportação da sentinela (--sentinela): as tabelas da sentinela não saem"]
    linhas += [f"  atraso de digitação aplicado às três janelas de quatro semanas: {aux['atraso_dias']} dias"]
    linhas += ["", "Conferência das saídas (nenhum dado de paciente):",
               f"  procurados {len(codigos)} códigos (CPF, CNS, ficha, requisição) e {len(nomes)} nomes lidos nesta rodada, e sequências de "
               f"{saidas.MIN_DIGITOS} ou mais dígitos: nada encontrado"]
    try:
        (destino / "numeros.json").write_text(json.dumps(numeros, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        (destino / "series.json").write_text(json.dumps(series, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        (destino / "tabelas_auxiliares.json").write_text(json.dumps(aux, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        (destino / "series_regioes.json").write_text(json.dumps(regioes, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        planilha.gravar(destino / planilha.NOME, numeros, series, aux, imagens[saidas.ESTADO],
                        {r: imagens[r] for r in regioes}, imagens_sg)
        for r, d in desenhos.items():
            pasta = destino / "figuras" / r
            pasta.mkdir(parents=True, exist_ok=True)
            for n in d:
                (pasta / f"figura_{n}.svg").write_text(d[n], encoding="utf-8", newline="\n")
                (pasta / f"figura_{n}.png").write_bytes(imagens[r][n])
        if desenhos_sg:
            pasta = destino / "figuras" / saidas.SENTINELA
            pasta.mkdir(parents=True, exist_ok=True)
            for n, v in desenhos_sg.items():
                (pasta / f"{n}.svg").write_text(v, encoding="utf-8", newline="\n")
                (pasta / f"{n}.png").write_bytes(imagens_sg[n])
        (destino / "registro.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8", newline="\n")
    except BaseException:                                   # saída pela metade não fica no disco
        saidas.apagar(destino)
        raise
    reg = calculo.regions()
    lugares = {saidas._nome(v) for c in ("municipio", "ads", "sr") for v in reg[c]}
    problemas = saidas.conferir(destino, codigos, nomes, entradas, lugares, unidades, com_sentinela)
    if problemas:                                          # o registro acima só fica no disco quando a conferência passa
        saidas.apagar(destino)
        raise Parou("a conferência das saídas achou " + "; ".join(problemas) + ". As saídas desta rodada foram apagadas e não devem ser "
                    "usadas; avise quem mantém o programa.")
    return destino


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Números e séries do informe de vírus respiratórios")
    ap.add_argument("--numero", type=int, required=True)
    ap.add_argument("--ano", type=int, required=True)
    ap.add_argument("--se", type=int, required=True)
    ap.add_argument("--ate", required=True, help="última data de digitação (SIVEP), AAAA-MM-DD")
    ap.add_argument("--ate-gal", help="última data de liberação (GAL), AAAA-MM-DD; sem ela, vale --ate")
    ap.add_argument("--srag", nargs="+", required=True, help="exportações de SRAG hospitalizado (ano anterior e ano corrente)")
    ap.add_argument("--gal", nargs="*", default=[], help="lotes novos do GAL")
    ap.add_argument("--srag-anteriores", nargs="*", default=[], help="exportações de SRAG de anos anteriores (só para a tabela de casos por ano)")
    ap.add_argument("--sentinela", nargs="*", default=[], help="exportação da ficha de síndrome gripal das unidades sentinela")
    ap.add_argument("--pasta", default=str(PASTA))
    ap.add_argument("--saida", help="pasta das saídas (só contagens); sem ela, PASTA/saida")
    ap.add_argument("--rodada", default=dt.date.today().isoformat())
    a = ap.parse_args(argv)
    a.ate_gal = a.ate_gal or a.ate
    try:
        destino = rodar(a)
    except Parou as e:
        print(f"PAROU: {e}")
        return 1
    print((destino / "registro.txt").read_text(encoding="utf-8"))
    print(f"Saídas em: {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
