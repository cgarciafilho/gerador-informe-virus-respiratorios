# Gerador do informe de vírus respiratórios (SIVEP-Gripe + GAL)

**Em construção.** Já roda a parte que lê as exportações e grava os números e as séries; figuras, tabelas auxiliares,
`.pptx` e o pacote para Windows ainda não existem. Este repositório vai guardar o programa que gera, a cada edição, as
figuras e as tabelas auxiliares do informe de vírus respiratórios da vigilância epidemiológica da Secretaria da Saúde do
Ceará (SESA-CE). A montagem do documento e a redação do texto continuam com a equipe.

O programa roda no computador de quem faz o informe, lê as exportações como elas saem dos sistemas e grava apenas
figuras, tabelas com contagens e um registro do que fez. Nenhum dado de paciente sai do computador nem entra neste
repositório: os testes usam arquivos inventados.

## O que entra

| Arquivo | De onde | Quando |
|---|---|---|
| SRAG hospitalizado do ano corrente (`.dbf`) | SIVEP-Gripe | toda edição |
| SRAG hospitalizado do ano anterior (`.dbf`) | SIVEP-Gripe | toda edição |
| Relatório de exames de vírus respiratórios (`.csv`) | GAL | toda edição, só o lote novo (até 90 dias) |

O programa guarda, na própria pasta, o acumulado do GAL das edições anteriores. O formato de cada arquivo está em
[docs/ENTRADAS.md](docs/ENTRADAS.md).

## O que sai (previsto para a primeira versão)

- as seis figuras do informe, em PNG;
- uma planilha com os números que o texto costuma citar e com a série de cada figura;
- as tabelas auxiliares (regiões de saúde, áreas descentralizadas, municípios);
- um `.pptx` com as figuras no lugar e as caixas de texto vazias;
- um registro da rodada, só com contagens, e a lista do que conferir.

## Regra de contagem

- **SRAG:** fichas de residentes no Ceará, pela semana dos primeiros sintomas, sem a segunda ficha da mesma pessoa em
  menos de 30 dias, digitadas até a data de corte.
- **Laboratório:** uma requisição conta uma vez, mesmo com mais de uma linha na exportação; residentes no Ceará; semana da
  coleta; resultado liberado até a data de corte. Amostra positiva = pelo menos um dos sete vírus detectável.
- **Vírus nos casos de SRAG:** casos com o vírus por RT-PCR sobre os casos com algum vírus identificado na ficha.
- **Período:** da mesma semana epidemiológica do ano anterior até a semana da edição; "últimas quatro semanas" são as
  quatro finais.

## Como rodar (parte já pronta)

Precisa de Python 3.11 ou mais novo e dos pacotes de `requirements.txt`.

    python app/rodar_informe.py --numero 30 --ano 2026 --se 49 --ate 2026-12-16 --ate-gal 2026-12-15 \
        --srag SRAG_2025.dbf SRAG_2026.dbf --gal lote_novo_1.csv lote_novo_2.csv

`--ate` é a última data de digitação aceita no SIVEP-Gripe e `--ate-gal` a última data de liberação aceita no GAL. Saem,
em `trabalho/saida/informe_<número>_<data>/`: `numeros.json`, `series.json`, `numeros_e_series.xlsx` (uma aba de números,
com numerador, denominador e a regra de cada um, e uma aba por série) e `registro.txt`. Só contagens.

A pasta `trabalho/acumulado/` guarda cópias das exportações do GAL como vieram, com dados de pacientes, para juntar aos
lotes das edições seguintes. Ela fica no computador de quem roda e não se compartilha; o `.gitignore` a deixa fora.

Depois de gravar, o programa abre as próprias saídas e procura qualquer sequência de 8 ou mais dígitos e qualquer CPF,
CNS, número de ficha, número de requisição ou nome de paciente (com três palavras ou mais) que ele tenha lido naquela
rodada. Se achar, apaga as saídas, para e diz o tipo e a quantidade, nunca o valor. O `registro.txt` diz quantos códigos
e nomes foram procurados. Nome de uma ou duas palavras, nome da mãe e endereço não são comparados.

O programa para, sem gravar saída, quando falta uma coluna que ele usa (e diz qual), quando há três dias seguidos ou mais
sem coleta no período dos lotes (lote faltando), quando uma exportação nova apagaria resultado de vírus já guardado e
quando a data de corte é anterior ao fim da semana do informe.

## Testes

    python tests/testar.py

Os testes criam exportações inventadas (nenhuma pessoa real) com casos plantados: segunda ficha da mesma pessoa em menos
de 30 dias, residente de outro estado, ficha digitada depois do corte, requisição com duas linhas, a mesma linha em dois
lotes, exames da semana 53, lote repetido, lote faltando e coluna faltando. Testam também a conferência das saídas: um número
longo, um CPF, uma requisição e um nome dos arquivos inventados são postos de propósito numa cópia das saídas e têm de
ser achados, e uma rodada em que a planilha recebe um CPF tem de parar sem deixar saída.

## Licença

MIT (arquivo `LICENSE`).
