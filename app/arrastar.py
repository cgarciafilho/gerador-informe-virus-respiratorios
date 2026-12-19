"""Modo de arrastar: recebe os arquivos da rodada em qualquer ordem, reconhece cada um pelo conteúdo, pergunta o que não
dá para tirar dos arquivos (número do informe, semana, datas de corte), mostra o que entendeu e, com o "S", chama a rodada.

É o que o gerar_informe.bat do pacote para Windows executa:  python -m arrastar ARQUIVO [ARQUIVO ...]

Reconhecimento:
  .csv                                lote do GAL (as colunas são conferidas depois, na leitura);
  .dbf com a coluna DT_SIN_PRI        SRAG hospitalizado; o ano mais frequente da data dos primeiros sintomas diz se é do
                                      período (ano da semana ou o anterior) ou de anos anteriores (só tabelas auxiliares);
  .dbf com a coluna DT_PRISINT        síndrome gripal das unidades sentinela.
Qualquer outro arquivo faz o programa parar e dizer o nome dele. Nada do conteúdo dos arquivos é mostrado.
"""
import datetime as dt
import os
import sys
from pathlib import Path

import pandas as pd

import rodar_informe
from nucleo import calculo
from nucleo.calculo import Parou

TENTATIVAS = 3
RECENTE = 120          # dias: semana digitada sem o ano tem de ter terminado há no máximo isso
ROTULOS = {"srag": "SRAG do período", "anteriores": "SRAG de anos anteriores (só tabelas auxiliares)", "gal": "GAL, lotes novos",
           "sentinela": "Síndrome gripal das unidades sentinela"}


def reconhecer(p: Path) -> tuple[str, int | None]:
    """("gal" | "srag" | "sentinela", ano mais frequente dos primeiros sintomas no caso do SRAG)."""
    if not p.is_file():
        raise Parou(f"arquivo não encontrado: {p.name}")
    ext = p.suffix.lower()
    if ext == ".csv":
        return "gal", None
    if ext == ".dbf":
        from dbfread import DBF
        try:
            tabela = DBF(str(p), encoding="latin-1", raw=True, load=False, char_decode_errors="replace")
            campos = {f.name.upper(): f.name for f in tabela.fields}
        except Exception as e:
            raise Parou(f"não consegui abrir {p.name} como .dbf ({type(e).__name__})") from None
        if "DT_SIN_PRI" in campos:
            c = campos["DT_SIN_PRI"]
            datas = pd.Series([r[c].decode("latin-1", "replace") if isinstance(r[c], bytes) else r[c] for r in tabela], dtype="object")
            ano = calculo.parse_dates(datas, calculo.FORMATOS_DATA).dt.year.mode()
            if not len(ano):
                raise Parou(f"{p.name}: nenhuma data de primeiros sintomas (DT_SIN_PRI) legível")
            return "srag", int(ano.iloc[0])
        if "DT_PRISINT" in campos:
            return "sentinela", None
        raise Parou(f"não reconheci {p.name}: o .dbf não tem a coluna DT_SIN_PRI (SRAG hospitalizado) nem DT_PRISINT (síndrome gripal)")
    raise Parou(f"não reconheci {p.name}: o programa lê .dbf do SIVEP-Gripe e .csv do GAL")


def separar(arquivos: list[Path], ano: int) -> dict[str, list[tuple[Path, int | None]]]:
    grupos = {k: [] for k in ROTULOS}
    for p in arquivos:
        tipo, y = reconhecer(p)
        if tipo == "srag" and y < ano - 1:
            tipo = "anteriores"
        if tipo == "srag" and y > ano:
            raise Parou(f"{p.name} é uma exportação de SRAG de {y}, depois do ano da semana pedida ({ano})")
        grupos[tipo].append((p, y))
    anos = {y for _, y in grupos["srag"]}
    faltam = [str(y) for y in (ano - 1, ano) if y not in anos]
    if faltam:
        raise Parou("faltou a exportação de SRAG hospitalizado de " + " e de ".join(faltam) + " (o período do informe vai da mesma semana "
                    "do ano anterior até a semana pedida)")
    return grupos


def perguntar(texto: str, ler, entrada=input) -> object:
    """Pergunta até TENTATIVAS vezes; `ler` devolve o valor ou levanta ValueError com a explicação."""
    for _ in range(TENTATIVAS):
        try:
            resposta = entrada(texto).strip()
        except EOFError:
            raise Parou("pergunta sem resposta") from None
        try:
            return ler(resposta)
        except ValueError as e:
            print(f"  Não entendi: {e}")
    raise Parou(f"{TENTATIVAS} respostas inválidas; rode de novo")


def ler_numero(r: str) -> int:
    if not r.isdigit() or not 0 < int(r) < 1000:
        raise ValueError("digite o número do informe, só algarismos (exemplo: 30)")
    return int(r)


def ler_semana(hoje: dt.date):
    def f(r: str) -> tuple[int, int]:
        partes = r.replace(" ", "").split("/")
        if len(partes) not in (1, 2) or not all(x.isdigit() for x in partes):
            raise ValueError("digite a semana, com ou sem o ano (exemplo: 49 ou 49/2026)")
        se = int(partes[0])
        com_ano = len(partes) == 2
        for ano in ([int(partes[1])] if com_ano else [hoje.year, hoje.year - 1]):
            try:
                fim = (calculo.week_start(ano, se) + pd.Timedelta(days=6)).date()
            except (Parou, SystemExit):
                continue
            # sem o ano, só vale a semana terminada há pouco: a 50 pedida em dezembro, antes de terminar, não vira a 50 do ano anterior
            if fim <= hoje and (com_ano or (hoje - fim).days <= RECENTE):
                return ano, se
        raise ValueError(f"a semana {r} não existe, ainda não terminou ou é antiga (para informe antigo, digite com o ano: {se}/{hoje.year - 1})")
    return f


def ler_data(hoje: dt.date, minimo: dt.date, padrao: dt.date, o_que: str):
    def f(r: str) -> dt.date:
        if not r:
            d = padrao
        else:
            try:
                d = dt.datetime.strptime(r, "%d/%m/%Y").date()
            except ValueError:
                raise ValueError("digite a data como dia/mês/ano (exemplo: 16/12/2026) ou só Enter") from None
        if d > hoje:
            raise ValueError(f"{d:%d/%m/%Y} ainda não chegou")
        if d < minimo:
            raise ValueError(f"{o_que} ({d:%d/%m/%Y}) é anterior ao fim da semana do informe ({minimo:%d/%m/%Y})")
        return d
    return f


def ler_sim(r: str) -> bool:
    if r.lower() in ("s", "sim"):
        return True
    if r.lower() in ("n", "nao", "não"):
        return False
    raise ValueError("responda S ou N")


def main(argv=None, entrada=input, hoje: dt.date | None = None, pasta: Path | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")
    arquivos = [Path(a) for a in (sys.argv[1:] if argv is None else argv)]
    hoje = hoje or dt.date.today()
    print(f"Informe de vírus respiratórios: gerador de figuras e tabelas. Versão {rodar_informe.VERSAO}.\n")
    if not arquivos:
        print("Nenhum arquivo recebido. Selecione os arquivos da rodada (as duas exportações de SRAG hospitalizado, os lotes novos\n"
              "do GAL e, se quiser as tabelas auxiliares completas, o SRAG de anos anteriores e a síndrome gripal da sentinela)\n"
              "e arraste todos juntos para cima do gerar_informe.bat. Veja o LEIA-ME.")
        return 1
    try:
        numero = perguntar("Número do informe (exemplo: 30): ", ler_numero, entrada)
        ano, se = perguntar("Semana epidemiológica do informe (exemplo: 49 ou 49/2026): ", ler_semana(hoje), entrada)
        fim = (calculo.week_start(ano, se) + pd.Timedelta(days=6)).date()
        ate = perguntar("Última data de digitação aceita no SIVEP-Gripe (dia/mês/ano; Enter = hoje): ",
                        ler_data(hoje, fim, hoje, "a data de corte"), entrada)
        ate_gal = perguntar(f"Última data de liberação aceita no GAL (dia/mês/ano; Enter = {ate:%d/%m/%Y}): ",
                            ler_data(hoje, fim, ate, "a data de corte do GAL"), entrada)
        print("\nLendo os nomes das colunas dos arquivos...")
        grupos = separar(arquivos, ano)
        inicio = calculo.week_start(ano, se).date()
        print(f"\nInforme nº {numero}, SE {se} de {ano} ({inicio:%d/%m/%Y} a {fim:%d/%m/%Y}).")
        print(f"Corte do SIVEP-Gripe (digitação): {ate:%d/%m/%Y}. Corte do GAL (liberação): {ate_gal:%d/%m/%Y}.")
        print("Arquivos reconhecidos:")
        for k, rotulo in ROTULOS.items():
            itens = [p.name + (f" ({y})" if y else "") for p, y in grupos[k]]
            print(f"  {rotulo}: " + (", ".join(itens) if itens else "nenhum"))
        if not grupos["gal"]:
            print("  (sem lote novo do GAL: valem só os lotes guardados nas rodadas anteriores)")
        if not perguntar("\nEstá certo? (S/N): ", ler_sim, entrada):
            print("Encerrado sem gravar nada.")
            return 1
    except Parou as e:
        print(f"\nPAROU: {e}")
        return 1
    rodada = hoje.isoformat()
    base = Path(pasta) if pasta else rodar_informe.PASTA
    args = ["--numero", str(numero), "--ano", str(ano), "--se", str(se), "--ate", ate.isoformat(), "--ate-gal", ate_gal.isoformat(),
            "--rodada", rodada, "--pasta", str(base), "--srag", *(str(p) for p, _ in grupos["srag"])]
    for opcao, k in (("--gal", "gal"), ("--srag-anteriores", "anteriores"), ("--sentinela", "sentinela")):
        if grupos[k]:
            args += [opcao, *(str(p) for p, _ in grupos[k])]
    print("\nCalculando. Pode levar alguns minutos.\n")
    rc = rodar_informe.main(args)
    if rc == 0:
        print("\nRESULTADO: OK")
        destino = base / "saida" / f"informe_{numero}_{rodada}"
        if os.name == "nt" and not os.environ.get("INFORME_SEM_ABRIR"):
            os.startfile(destino)                                # abre a pasta das saídas no Explorador de Arquivos
    else:
        print("\nRESULTADO: PAROU. Nenhuma saída foi gravada. Leia a linha PAROU acima.")
    return rc


if __name__ == "__main__":
    sys.exit(main())
