# Gerador do informe de vírus respiratórios (SIVEP-Gripe + GAL)

**Em construção: ainda não há programa para usar.** Este repositório vai guardar o programa que gera, a cada edição, as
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

## Licença

MIT (arquivo `LICENSE`).
