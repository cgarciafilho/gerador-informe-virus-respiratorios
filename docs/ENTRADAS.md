# Arquivos de entrada

Rascunho. As listas abaixo saem das regras de contagem já testadas; os nomes de coluna são os das exportações estaduais
de dezembro de 2026. Antes de cada rodada o programa confere se as colunas existem e para, dizendo qual falta.

## 1. SRAG hospitalizado (SIVEP-Gripe), `.dbf`

Dois arquivos por edição: ano corrente e ano anterior.

| Uso | Colunas |
|---|---|
| Semana e corte | `DT_SIN_PRI`, `DT_NOTIFIC`, `DT_DIGITA` |
| Residência | `SG_UF`, `CO_MUN_RES` |
| Classificação | `CLASSI_FIN` |
| Sexo e idade | `CS_SEXO`, `NU_IDADE_N`, `TP_IDADE`, `DT_NASC` |
| Vírus por RT-PCR | `TP_FLU_PCR`, `PCR_SARS2`, `PCR_VSR`, `PCR_RINO`, `PCR_ADENO`, `PCR_METAP` |
| Algum vírus na ficha | as colunas `PCR_*` e `AN_*` de resultado e `TP_FLU_AN` |
| Mesma pessoa (só em memória, nunca gravado) | `NU_CPF`, `NU_CNS`, `NM_PACIENT`, `DT_NASC`, `CS_SEXO` |
| Identificação da ficha (só em memória) | `NU_NOTIFIC`, `CO_MUN_NOT` |

## 2. Exames de vírus respiratórios (GAL), `.csv`

Relatório de exames com 68 colunas, em lotes de até 90 dias. O programa junta o lote novo ao acumulado: a requisição que
reaparece é trocada inteira pela versão mais nova. Os lotes de uma
mesma rodada podem se sobrepor: a linha idêntica conta uma vez. Da versão antiga de uma requisição trocada fica só a linha
liberada antes da primeira liberação da rodada nova.

| Uso | Colunas |
|---|---|
| Unidade de contagem (só em memória) | `Requisição` |
| Semana e corte | `Data da Coleta`, `Data da Liberação` |
| Residência | `Estado de Residência`, `IBGE Município de Residência` |
| Resultado | `Influenza A`, `Influenza B`, `Coronavírus SARS-CoV2`, `Vírus Sincicial Respiratório`, `Rinovírus`, `Adenovírus`, `Metapneumovírus`; subtipagem: `Vírus sincicial respiratório A`, `Vírus sincicial respiratório B` |
| Sexo e idade | `Sexo`, `Idade`, `Tipo Idade` |

Valores de resultado contados: `Detectável` e `Não Detectável`.

## 3. Só para as tabelas auxiliares (opcionais)

**SRAG hospitalizado de anos anteriores** (`--srag-anteriores`, `.dbf`, mesmas colunas do item 1): alimentam só a tabela de
casos por semana de cada ano. Entram as fichas de ano epidemiológico anterior ao do arquivo mais antigo de `--srag` e que não
estejam nos arquivos de `--srag`. Sem eles, essa tabela só tem os anos dos arquivos do período.

**Síndrome gripal das unidades sentinela** (`--sentinela`, `.dbf`). Sem ele, as tabelas da sentinela não saem.

| Uso | Colunas |
|---|---|
| Semana e corte | `DT_PRISINT`, `DT_DIGITA` |
| Unidade e município da unidade (o código da unidade só em memória) | `COD_UNID`, `COD_MUNIC` |
| Resultado | `PCR_RESUL`, `PCR_FLU`, `PCR_SARS2`, `PCR_VRS`, `PCR_RINO`, `PCR_ADENO`, `PCR_METAP` |
| Conferência de códigos | `CLASSI_FIN`, `TP_IDADE` |
| Identificação da ficha (só em memória) | `NUM_REGIST`, `COD_MUNIC` |

Conta a ficha, sem tirar duplicadas. Analisada: `PCR_RESUL` 1 ou 2; positiva: `PCR_RESUL` 1. Um código fora do dicionário
da ficha faz o programa parar e dizer a coluna.

As tabelas auxiliares usam também, do item 1: `UTI`, `SUPORT_VEN`, `EVOLUCAO`, `DT_EVOLUCA`.

## 4. Tabelas que vêm com o programa

Municípios do Ceará com região de saúde e área descentralizada; malha municipal do IBGE; população por município e ano,
de 2008 a 2026 (se o ano do informe não estiver na tabela, o programa para e pede a versão nova); e a lista das unidades que
aparecem na ficha de síndrome gripal por erro de cadastro e não são sentinela.
