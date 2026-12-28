# Gerador do informe de vírus respiratórios (SIVEP-Gripe + GAL)

**Baixar para Windows (versão 0.6.0):**
[gerador_informe_virus_respiratorios_v0.6.0.zip](https://github.com/cgarciafilho/gerador-informe-virus-respiratorios/releases/download/v0.6.0/gerador_informe_virus_respiratorios_v0.6.0.zip)
(37 MB, já com o Python e as bibliotecas; SHA-256 `9b42aa65e2681baf1b95d9851f4bb11247d1d7d4775f334cec70075516e93396`).
Descompacte e leia o `LEIA-ME.txt`.

**Em teste.** Lê as exportações e grava os números, as séries, as figuras e as tabelas auxiliares. As versões 0.3.0 e 0.5.0
já rodaram com as exportações reais num computador da SESA-CE, e as saídas foram conferidas contra uma contagem feita por
outro programa. Este repositório guarda o programa que
gera, a cada edição, as figuras e as tabelas auxiliares do informe de vírus respiratórios da vigilância epidemiológica da Secretaria da Saúde do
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

## O que sai

- as seis figuras do informe, em PNG e SVG, do estado e de cada uma das 5 regiões de saúde, cada conjunto na sua pasta;
- uma planilha para quem redige (`tabelas_do_informe.xlsx`): sumário com links, uma aba por figura, resumo das quatro
  últimas semanas e as tabelas auxiliares (regiões de saúde, áreas descentralizadas, municípios, idade, gravidade, óbitos,
  sentinela), com número e % lado a lado;
- um registro da rodada, só com contagens, e a lista do que conferir.

O programa não gera o documento do informe (`.pptx`): entrega as imagens e os números, e a equipe monta e redige no
arquivo dela. Trocar figuras por cima do documento de uma edição anterior deixaria texto antigo ao lado de figura nova.

## Regra de contagem

- **SRAG:** fichas de residentes no Ceará, pela semana dos primeiros sintomas, sem a segunda ficha da mesma pessoa em
  menos de 30 dias, digitadas até a data de corte.
- **Laboratório:** uma requisição conta uma vez, mesmo com mais de uma linha na exportação; residentes no Ceará; semana da
  coleta; resultado liberado até a data de corte. Amostra positiva = pelo menos um dos sete vírus detectável.
- **Vírus nos casos de SRAG:** casos com o vírus por RT-PCR sobre os casos com algum vírus identificado na ficha.
- **Período:** da mesma semana epidemiológica do ano anterior até a semana da edição; "últimas quatro semanas" são as
  quatro finais.

## Como rodar no Windows, sem instalar nada

O pacote (`gerador_informe_virus_respiratorios_v<versão>.zip`) leva o Python e as bibliotecas dentro dele. Descompacte
em uma pasta, selecione os arquivos da rodada e arraste todos juntos para cima de `gerar_informe.bat`. O programa
reconhece cada arquivo pelo conteúdo (a ordem e os nomes não importam), pergunta o número do informe, a semana
epidemiológica e as duas datas de corte, mostra o que entendeu e só calcula depois do "S". O passo a passo, as perguntas
e os motivos de parada estão no `LEIA-ME.txt` do pacote.

Para montar o zip (em Linux, com rede até python.org e PyPI): `./build_windows_zip.sh`. O roteiro confere o sha256 do
Python embutível, usa versões fixas das bibliotecas e grava em `app/CONTEUDO.txt` o que entrou.

## Como rodar pela linha de comando

Precisa de Python 3.11 ou mais novo e dos pacotes de `requirements.txt`.

    python app/rodar_informe.py --numero 30 --ano 2026 --se 49 --ate 2026-12-16 --ate-gal 2026-12-15 \
        --srag SRAG_2025.dbf SRAG_2026.dbf --gal lote_novo_1.csv lote_novo_2.csv \
        --srag-anteriores SRAG_2023.dbf SRAG_2024.dbf --sentinela SG_2026.dbf

As duas últimas opções são para as tabelas auxiliares e podem faltar (o registro da rodada diz o que não saiu por isso).

`--ate` é a última data de digitação aceita no SIVEP-Gripe e `--ate-gal` a última data de liberação aceita no GAL. Saem,
em `trabalho/saida/informe_<número>_<data>/`:

- `numeros.json` e `series.json` (números do texto, com numerador, denominador e regra, e as séries das figuras);
- `figuras/Ceará/figura_1` a `figura_6`, cada uma em `.png` (para colar no documento) e em `.svg` (o desenho, que amplia
  sem perder qualidade), e as mesmas seis em `figuras/<região>/` para cada região de saúde, só com os residentes nos
  municípios dela (eixo próprio, a partir do zero; a soma das regiões é conferida com o estado em toda rodada);
- `series_regioes.json` (as séries das figuras de cada região);
- com `--sentinela`, `figuras/Sentinela/`: `semanas` (fichas de síndrome gripal por semana, divididas em com vírus detectado,
  sem vírus detectado e sem resultado de RT-PCR, com a linha de positividade), `calendario` (unidade × semana, com os
  vírus detectados) e `mapa` (um mapa por trimestre epidemiológico, uma rosca por unidade: cor = vírus, área = número de
  detecções, mesma escala nos quatro; o ponto é o centro do município, não o endereço da unidade);
- `tabelas_auxiliares.json` (as tabelas auxiliares, para programa ler);
- `tabelas_do_informe.xlsx`, feita só a partir desses três `.json`: sumário com links (e "voltar ao sumário" em cada aba),
  nomes por extenso, número e % lado a lado com o denominador no subtítulo, as quatro últimas semanas em cinza, total em
  negrito e escala de cor por coluna nas %; a regra de cada número na aba "Como foi calculado";
- `registro.txt`, com o que foi lido e o que foi conferido.

Só contagens.

| Figura | O que mostra |
|---|---|
| 1 | amostras analisadas por semana e positividade de cada vírus (% das amostras analisadas) |
| 2 | amostras positivas por semana e participação de cada vírus (% das positivas) |
| 3 | casos de SRAG por semana, por classificação final |
| 4 | vírus identificados por RT-PCR nos casos de SRAG, por semana; o número sobre a barra soma os vírus (um caso com dois vírus conta duas vezes) |
| 5 | casos de SRAG das últimas quatro semanas por faixa de idade e sexo |
| 6 | casos de SRAG das últimas quatro semanas por município de residência, com os dez municípios com mais casos |

Todo eixo de valor começa no zero. A faixa sombreada no fim das figuras por semana marca as quatro últimas semanas, ainda
sujeitas a atraso de digitação e de liberação. As imagens são desenhadas pelo próprio programa, com a fonte que vem na
pasta `app/fontes/`, e saem iguais em qualquer computador.

Abas da planilha `tabelas_do_informe.xlsx`, na ordem do informe (o sumário as agrupa nestas seções):

| Seção | Aba | O que tem |
|---|---|---|
| | Sumário | link para cada aba, datas de corte e como ler |
| 1. GAL | Fig 1 GAL positividade, Fig 2 GAL entre positivas | a figura da rodada e, embaixo, a tabela dela, por semana |
| | GAL nas três janelas | quatro últimas semanas, quatro anteriores e mesmas semanas do ano anterior: amostras, positividade geral e de cada vírus |
| | GAL 4 sem por idade, por região | o mesmo, nas quatro últimas semanas, por faixa etária e por região de saúde |
| 2. SRAG | Fig 3 SRAG classificação, Fig 4 SRAG vírus | a figura e a tabela por semana, com n e % (na Fig 4: casos, casos com algum vírus, vírus identificados e cada vírus) |
| | SRAG classificação 4 sem, SRAG vírus 4 sem | as quatro últimas semanas, com % e gráfico de barras |
| | Fig 5 Idade e sexo, Fig 6 Municípios 4 sem | a figura e a tabela das quatro semanas |
| | SRAG vírus por idade | quatro últimas semanas: casos, com algum vírus e cada vírus por RT-PCR |
| | Casos por ano | casos de SRAG por semana, um ano por coluna |
| | Atraso de digitação | quanto a contagem de quatro semanas cresceu depois do prazo, em 13 janelas antigas |
| | Janelas por região | casos nas três janelas por região de saúde e área descentralizada, com variação % e população |
| 3. Gravidade e óbitos | Gravidade por classificação, por idade | período: UTI, ventilação e evolução, com a parte sem informação |
| | Óbitos por semana, Óbitos 4 sem, Óbitos por idade | óbitos por SRAG pela semana do óbito; as quatro últimas semanas com gráfico |
| 4. Sentinela | Sentinela por semana; Sentinela, resumo por unidade; Sentinela por unidade | fichas de síndrome gripal das unidades sentinela no ano, com o gráfico semanal; resumo por unidade (ano e quatro últimas semanas, vírus mais frequente, última semana com ficha e com resultado) com o calendário e o mapa; tabela por unidade e semana (só com `--sentinela`) |
| Consulta | Números do texto, Municípios, Como foi calculado | números do texto com numerador e denominador; os 184 municípios; a regra de cada número |
| 5 ou 6. Figuras por região | Região Cariri, Fortaleza, Litoral Leste, Norte, Sertão Central | as seis figuras da região, uma embaixo da outra |

Os gráficos e as figuras entram na planilha como imagem, desenhados pelo próprio programa (as figuras são os mesmos `figura_N.png`).

As três janelas de quatro semanas são contadas com o mesmo atraso de digitação (o do próprio informe): a contagem de hoje
de uma janela antiga já recebeu fichas atrasadas e não se compara com a de uma janela recente. Internação em UTI,
ventilação e óbito são calculados sobre todos os casos, com e sem o campo preenchido: são um piso.

A unidade sentinela aparece pelo nome do município e, quando o município tem mais de uma unidade com ficha no ano do
informe, com letra (A, B, C) na ordem crescente do código da unidade. Nenhum código nem nome de unidade vai para as saídas,
e a conferência das saídas procura esses códigos. A letra de uma unidade pode mudar de um ano para outro, se outra unidade
do mesmo município passar a ter ou deixar de ter ficha. Uma unidade sentinela não representa a sua região.

A pasta `trabalho/acumulado/` guarda cópias das exportações do GAL como vieram, com dados de pacientes, para juntar aos
lotes das edições seguintes. Ela fica no computador de quem roda e não se compartilha; o `.gitignore` a deixa fora.

Depois de gravar, o programa abre as próprias saídas e procura qualquer sequência de 8 ou mais dígitos e qualquer CPF,
CNS, número de ficha, número de requisição ou nome de paciente (com três palavras ou mais) que ele tenha lido naquela
rodada. Se achar, apaga as saídas, para e diz o tipo e a quantidade, nunca o valor. Das figuras, o `.svg` é lido por inteiro; o
`.png` é a imagem desse mesmo desenho. O `registro.txt` diz quantos códigos
e nomes foram procurados. Nome de uma ou duas palavras, nome da mãe e endereço não são comparados.

O programa para, sem gravar saída, quando falta uma coluna que ele usa (e diz qual), quando há três dias seguidos ou mais
sem coleta no período dos lotes (lote faltando), quando uma exportação nova apagaria resultado de vírus já guardado e
quando a data de corte é anterior ao fim da semana do informe. Se parar depois de começar a gravar, apaga o que gravou.

## Testes

    python tests/testar.py

Os testes criam exportações inventadas (nenhuma pessoa real) com casos plantados: segunda ficha da mesma pessoa em menos
de 30 dias, residente de outro estado, ficha digitada depois do corte, requisição com duas linhas, a mesma linha em dois
lotes, exames da semana 53, lote repetido, lote faltando e coluna faltando. Testam também a conferência das saídas: um número
longo, um CPF, uma requisição e um nome dos arquivos inventados são postos de propósito numa cópia das saídas e têm de
ser achados, e uma rodada em que a planilha recebe um CPF tem de parar sem deixar saída. Nas figuras, conferem que cada barra começa
no zero, que os valores desenhados somam os totais da tabela e que duas rodadas iguais dão a mesma imagem. Nas tabelas
auxiliares, conferem que elas fecham com os números do informe, que a ficha repetida entre arquivos não conta duas vezes,
que a unidade que não é sentinela fica fora e que um código de unidade posto numa saída é achado.

## Fontes e referências

### Regras tiradas dos scripts do Ministério da Saúde

Duas regras deste programa vêm dos scripts de SRAG da CGCOVID, do Ministério da Saúde. Nenhuma linha do código em R foi
copiada: o programa é em Python e as regras foram reescritas. Os autores pedem a citação abaixo, e a licença deles (MIT)
e o arquivo de citação estão, como publicados, na pasta `referencias/`.

> Osowski, G. V., de Carvalho, M., Filho, A. P. da S., Gomes, M. F. C. da C., CGCOVID/DEDT/SVSA/MS. (2025). Script em R
> para análise descritiva dos dados de SRAG: Informe Epidemiológico Semanal. Ministério da Saúde, Brasil. Disponível em:
> https://gitlab.com/cgcovid/dados-publicos (pasta `Scripts/Srag Nacional`).

Lidos em 29/09/2026 e conferidos de novo em 19/12/2026 (o `README.txt`, o `Script 1. LimpezaClassificao.R` e o
`CITATION.md` não tinham mudado; último commit do repositório nessa data: `846abd84`, de 15/12/2026).

| Regra | De onde vem | Onde está aqui | O que é diferente |
|---|---|---|---|
| Fichas duplicadas de SRAG: dentro do grupo da mesma pessoa, a ficha com primeiros sintomas a menos de 30 dias da anterior sai; primeiro por CPF, depois por CNS; ficha sem CPF e sem CNS não é comparada | `README.txt`, "Etapa 1: limpeza de duplicidade" | `dedup` e `drop_duplicates_ms`, em `app/nucleo/calculo.py` | O Ministério agrupa por identificador, nome, nome da mãe, nascimento e sexo; aqui o nome da mãe não entra. Entre fichas com a mesma data, fica a de mais campos preenchidos, contados só nas colunas que o programa lê |
| Campos da ficha que dizem que um vírus foi identificado (por exemplo, covid-19: `PCR_SARS2` = 1, `AN_SARS2` = 1 ou `CLASSI_FIN` = 5) | `Script 1. LimpezaClassificao.R`, variáveis `covid_caso`, `influenza_*_caso`, `vsr_caso`, `adenovirus_caso`, `rinovirus_caso`, `metapneumo_caso`, `parainfluenza_caso`, `bocavirus_caso` e `outros_virus_caso` | `agents`, em `app/nucleo/calculo.py`; define os "casos de SRAG com algum vírus", denominador do percentual de cada vírus na planilha de números | Influenza A e B contadas por vírus, sem separar subtipo e linhagem; parainfluenza, bocavírus e outros vírus num grupo só |

Não vêm de lá: o filtro de sinais e sintomas do Script 1 (este programa conta toda ficha de SRAG hospitalizado, sem esse
filtro), os gráficos, as séries históricas e os limiares.

### Documentação usada

| Documento | Para quê | Versão e acesso |
|---|---|---|
| Dicionário de dados e ficha do SIVEP-Gripe, SRAG hospitalizado (Ministério da Saúde, openDataSUS, https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/SRAG/) | Nomes e códigos dos campos lidos (`CLASSI_FIN`, `PCR_*`, `AN_*`, `TP_FLU_PCR`, `TP_IDADE`, `DT_SIN_PRI`, `DT_DIGITA`, `SG_UF`, `CO_MUN_RES`, `CS_SEXO`) | Documento de 25/05/2023; acesso em 29/09/2026 |
| Exportação "relatório de epidemiologia por exame" do GAL | Nomes das 68 colunas, lidos da própria exportação (`tests/colunas_gal_68.txt`). Os manuais do GAL consultados (DATASUS, v1.0.7, 2009; GO, v2.4.1, 2013) não trazem dicionário da exportação | Exportação de 16/12/2026 |
| Informe nº 25/2026 da SESA-CE, "Cenário epidemiológico dos vírus respiratórios", p. 5, Figura 4 (https://www.ce.gov.br/saude/wp-content/uploads/sites/64/2020/02/INFORME-No25_2026-Cenario-epidemiologico-dos-virus-respiratorios-2026.pdf) | Faixas de idade da Figura 5 | 11/09/2026 |
| Informes semanais de vírus respiratórios da SESA-CE, 2024 a 2026 | Modelo das seis figuras | Até o nº 30/2026 |
| Lista de Superintendências Regionais e Áreas Descentralizadas de Saúde da SESA-CE (184 municípios, 22 ADS, 5 SR) | `app/tabelas/regioes_saude_ce.csv` | Documento de 2022 |
| Malha municipal do IBGE, API de malhas v3 (https://servicodados.ibge.gov.br/api/v3/malhas/estados/23?formato=application/json&qualidade=intermediaria&intrarregiao=municipio) | Contornos do mapa da Figura 6 (`app/tabelas/malha_ce_municipios_topo.json`), lidos sem biblioteca externa | Baixada em 01/10/2026; a API não informa o ano de referência |
| Dicionário de dados da ficha de síndrome gripal do SIVEP-Gripe (Ministério da Saúde, área de documentação do sistema) | Nomes e códigos dos campos da sentinela (`PCR_RESUL`, `PCR_FLU`, `PCR_VRS`, `COD_UNID`, `COD_MUNIC`, `DT_PRISINT`) | Documento de 25/05/2023; acesso em 02/10/2026 |
| População residente por município: IBGE/DATASUS, série POPSVS (ftp://ftp.datasus.gov.br/dissemin/publicos/IBGE/POPSVS/), 2008 a 2025; IBGE, estimativas da população, SIDRA tabela 6579, 2026 | `app/tabelas/populacao_ce_municipio_ano.csv`, somada por município | POPSVS: arquivos de 07/01/2025 e 29/10/2025; tabela 6579: consulta de outubro de 2026 |
| Guia de vigilância integrada da covid-19, influenza e outros vírus respiratórios de importância em saúde pública (Ministério da Saúde, 1ª ed., 2024) | Consultado para as definições de SRAG e de duplicidade; nenhuma regra do programa é copiada dele | Acesso em 29/09/2026 |

A semana epidemiológica vai de domingo a sábado e pertence ao ano em que cai a sua quarta-feira. O cálculo foi conferido,
no desenvolvimento, contra o campo `SEM_PRI` das exportações do SIVEP-Gripe.

### Programas e arquivos de terceiros

| O quê | Uso | Licença |
|---|---|---|
| Python 3 e as bibliotecas pandas 3.0.6, dbfread 2.0.7 e openpyxl 3.1.5 | Leitura das exportações e planilha de saída | pandas: BSD de 3 cláusulas; dbfread e openpyxl: MIT |
| resvg-py 0.5.0 (https://github.com/baseplate-admin/resvg-py) | Transforma o desenho (SVG) em imagem (PNG) | MIT |
| Fonte Liberation Sans 2.1, Regular e Bold (https://github.com/liberationfonts) | Letras das figuras; vai em `app/fontes/` | SIL Open Font License 1.1 (`app/fontes/LICENCA-Liberation.txt`) |

## Licença

MIT (arquivo `LICENSE`). O que é de terceiros, com a licença de cada um, está em "Fontes e referências", acima.
