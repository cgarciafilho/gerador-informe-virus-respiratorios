"""Rodada do informe de vírus respiratórios: lê as exportações, calcula e grava números e séries.

Uso:
    python rodar_informe.py --numero 30 --ano 2026 --se 49 --ate 2026-12-16 --ate-gal 2026-12-15 \
        --srag SRAG_2025.dbf SRAG_2026.dbf --gal lote1.csv lote2.csv [--pasta PASTA] [--rodada AAAA-MM-DD]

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

from nucleo import calculo, figuras, imagem, juncao, preparo, saidas
from nucleo.calculo import Parou

warnings.simplefilter("ignore", pd.errors.PerformanceWarning)
VERSAO = "0.1.0"
ALTURAS = {1: 403, 2: 403, 3: 299, 4: 299, 5: 427, 6: 495}     # altura de cada figura em px (largura 1000; Figura 5, 690)
SRAG_COLUNAS = {"DT_SIN_PRI", "DT_NOTIFIC", "DT_DIGITA", "SG_UF", "CO_MUN_RES", "CLASSI_FIN", "CS_SEXO", "NU_IDADE_N", "TP_IDADE",
                "PCR_SARS2", "AN_SARS2", "PCR_FLUASU", "TP_FLU_PCR", "TP_FLU_AN", "PCR_FLUBLI", "PCR_VSR", "AN_VSR", "PCR_RINO",
                "PCR_ADENO", "AN_ADENO", "PCR_METAP", "PCR_PARA1", "PCR_PARA2", "PCR_PARA3", "PCR_PARA4", "AN_PARA1", "AN_PARA2",
                "AN_PARA3", "PCR_BOCA", "PCR_OUTRO", "AN_OUTRO"}
SRAG_PAPEIS = {"cpf", "cns", "nome", "data_nascimento", "sexo", "registro"}
RODADA = r"\d{4}-\d{2}-\d{2}[a-z]?"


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


def planilha(destino: Path, numeros: dict, series: dict) -> None:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "numeros"
    ws.append(["chave", "o que é", "valor", "como aparece no texto", "numerador", "denominador", "regra do numerador", "regra do denominador"])
    for k, v in numeros.items():
        ws.append([k, v["o_que"], v["valor"], v["texto"], v["num"], v["den"], v["regra"], v["regra_den"]])
    for nome in ("gal", "classe", "virus"):
        ws = wb.create_sheet(nome)
        cols = list(next(iter(series[nome].values())))
        ws.append(["ano", "semana"] + cols)
        for wk, row in series[nome].items():
            ws.append([int(wk) // 100, int(wk) % 100] + [row[c] for c in cols])
    ws = wb.create_sheet("idade_sexo")
    ws.append(["faixa", "feminino", "masculino"])
    for b, row in series["idade"].items():
        ws.append([b, row["F"], row["M"]])
    ws = wb.create_sheet("municipios")
    ws.append(["código", "município", "casos nas quatro semanas"])
    for c, n in sorted(series["mun"].items(), key=lambda kv: (-kv[1], series["nomes"][kv[0]])):
        ws.append([c, series["nomes"][c], n])
    wb.save(destino)


def rodar(a) -> Path:
    base = Path(a.pasta)
    acumulado = base / "acumulado" / "gal"
    notas = guardar_lotes([Path(p) for p in a.gal], acumulado, a.rodada)
    rodadas = ler_gal(acumulado)
    gal, lotes, historico, _ = juncao.juntar([(n, d) for n, d, _ in rodadas])
    srag, resumo_srag = ler_srag([Path(p) for p in a.srag])
    codigos, nomes = saidas.identificadores([srag] + [d for _, d, _ in rodadas])
    entradas = {Path(p).name for p in a.srag} | {p.name for p in acumulado.glob("*/*")}
    a.sivep = [r["arquivo"] for r in resumo_srag]
    a.regra = "informe"
    if min(pd.Timestamp(a.ate), pd.Timestamp(a.ate_gal)) < calculo.week_start(a.ano, a.se) + pd.Timedelta(days=6):
        raise Parou(f"a data de corte ({a.ate}; GAL {a.ate_gal}) é anterior ao fim da SE {a.se} de {a.ano}")
    numeros, series = calculo.compute(srag, gal, a)
    series = json.loads(json.dumps(series))
    desenhos = figuras.desenhar(series, ALTURAS)                  # tudo em memória antes de gravar qualquer saída
    imagens = {n: imagem.png(svg) for n, svg in desenhos.items()}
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
    linhas += ["", "Conferência das saídas (nenhum dado de paciente):",
               f"  procurados {len(codigos)} códigos (CPF, CNS, ficha, requisição) e {len(nomes)} nomes lidos nesta rodada, e sequências de "
               f"{saidas.MIN_DIGITOS} ou mais dígitos: nada encontrado"]
    try:
        (destino / "numeros.json").write_text(json.dumps(numeros, ensure_ascii=False, indent=1), encoding="utf-8")
        (destino / "series.json").write_text(json.dumps(series, ensure_ascii=False, indent=1), encoding="utf-8")
        planilha(destino / "numeros_e_series.xlsx", numeros, series)
        for n in desenhos:
            (destino / f"figura_{n}.svg").write_text(desenhos[n], encoding="utf-8")
            (destino / f"figura_{n}.png").write_bytes(imagens[n])
        (destino / "registro.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    except BaseException:                                   # saída pela metade não fica no disco
        saidas.apagar(destino)
        raise
    problemas = saidas.conferir(destino, codigos, nomes, entradas, {saidas._nome(v) for v in series["nomes"].values()})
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
    ap.add_argument("--pasta", default=str(Path(__file__).resolve().parent.parent / "trabalho"))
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
