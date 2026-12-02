# GeoClima

Atlas de análise climática e territorial para portfólio. O piloto reúne um mapa
interativo de São José dos Campos (SP) e o Observatório Histórico de Chuvas.
O seletor também abre o perfil de Cristina (MG), com território, ruas, dados
do IBGE, o decreto municipal sobre a inundação de 24 de novembro de 2026
e o decreto estadual de reconhecimento das enxurradas de janeiro de 2026.
Os dois municípios têm hidrografia da ANA, seleção de cursos d’água nomeados
no mapa e uma síntese elaborada com IA a partir de fontes oficiais. A análise
fica salva no projeto e é exibida conforme o município selecionado.

## Consultar acontecimentos

Selecione o município e use **Data da pesquisa**. Escolha um dia ou marque
duas datas no mesmo calendário para consultar um intervalo inclusivo. Os acontecimentos aparecem abaixo dos
filtros, com a data, a tipologia e a fonte. A consulta abre no registro municipal
mais recente do recorte. Para experimentar, selecione **Cristina** em
**24/11/2026** ou **São José dos Campos** em **27/01/2026**.

O seletor inclui os 645 municípios de São Paulo, além de Cristina (MG).
Os mapas estaduais usam limites simplificados e áreas oficiais de 2025.
Os mapas paulistas têm enquadramento municipal e urbano (maior área urbanizada
do IBGE em 2022), faces de logradouros de 2022, bairros onde há polígonos do
IBGE e consultas por município à ANA e ao SGB. O recorte estadual da ANA inclui
trechos com nome próprio ou área de contribuição a montante de pelo menos
5 km². A cobertura cartográfica depende da fonte. As análises locais dos
episódios ficam nos perfis do piloto.
Para refazer a malha paulista, baixe o ZIP do IBGE e execute
`.\.venv\Scripts\python.exe municipios_sp.py data/raw/SP_Municipios_2025.zip`.
Para refazer as demais camadas locais, execute `area_urbana_sp.py` com o ZIP
de áreas urbanizadas, `ruas_sp.py` com o ZIP estadual de faces de logradouro
e `camadas_sp.py` com a malha estadual de bairros.

O histórico reúne registros de São Paulo e de Cristina na edição 1991–2025 do
[Atlas Digital do MIDR](https://atlasdigital.mdr.gov.br/paginas/downloads.xhtml)
e documentos oficiais selecionados de 2026. Para refazer a importação da edição
vigente do projeto, baixe o CSV e execute
`.\.venv\Scripts\python.exe ocorrencias.py data/raw/nome-do-arquivo.csv`.
Um resultado vazio corresponde à cobertura dessas fontes. O observatório
mostra precipitação somente para datas que cruzam as medições carregadas.
O Cemaden e a camada de inundação consultada no SGB não retornaram registros
locais para Cristina. Os ZIPs de bairros do IBGE não contêm polígonos para
nenhum dos municípios do piloto.
O mapa abre com o limite municipal oficial e a camada de suscetibilidade a
inundação do SGB (ano 2019 no serviço). O painel abre com um recorte oficial do
Cemaden de 1º de dezembro de 2026, com acumulados por pluviômetro e janela.
Na aba **Série anual**, com os dados do INMET preparados, o observatório
mostra totais diários e mensais, maior valor entre dias completos, cobertura
horária, lacunas e exportação diária em CSV.

## Abrir no Windows

No PowerShell, abra a pasta deste projeto. Use Python 3.11 ou 3.12.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Preparar os dados

O GitHub Actions consulta o Cemaden a cada 20 minutos e arquiva a leitura mais
recente de cada estação paulista por data UTC na branch `dados-clima`. O
Streamlit lê o arquivo público usando cache de até 20 minutos. Para um intervalo,
o gráfico usa o último dia com registros disponíveis no município. A rotina
preserva dias anteriores e só registra mudanças. As janelas do Cemaden são
acumulados móveis e têm horários de fim próprios por estação. Uma execução
agendada pode atrasar e as estações podem passar intervalos sem transmitir.

As ruas são as faces de logradouros do Censo 2022 do IBGE. Os recortes locais
vêm compactados na pasta `data/`. Para reproduzir a extração, salve os ZIPs
estaduais com os nomes `SP-ruas.zip` e `MG-ruas.zip` e execute
`.\.venv\Scripts\python.exe cartografia.py data/raw --camada ruas`.

Para refazer a consulta hidrográfica no recorte municipal, execute
`.\.venv\Scripts\python.exe hidrografia.py`. A BHO Multiescalas 6.2.4
tem trechos sem nome e pode omitir cursos menores. O seletor usa as grafias
da ANA. A lista de referência também cita os cursos identificados nos
documentos municipais e estaduais.

O recorte do Cemaden e a camada do SGB vêm no arquivo `data/atlas_oficial.json`.
Para regenerá-lo a partir dos serviços públicos, execute
`.\.venv\Scripts\python.exe dados_atlas.py`. A atualização do recorte é manual e
substitui a cópia local. Os horários de fechamento das janelas variam conforme a
estação e aparecem na tabela e no gráfico.

O primeiro recorte de referência é 2024, estação automática INMET **A728 — Taubaté**.
Ela fica fora de São José dos Campos. Seu uso é regional e cada medição representa
o local do instrumento. O limite municipal simplificado do IBGE vem junto com o projeto.

```powershell
.\.venv\Scripts\python.exe geoclima.py --anos 2024
```

Se o download automático falhar, baixe `2024.zip` na página de
[Dados Históricos Anuais do INMET](https://portal.inmet.gov.br/dadoshistoricos/).
Guarde o ZIP original em `data/raw/2024.zip` e rode:

```powershell
.\.venv\Scripts\python.exe geoclima.py --anos 2024 --zips data/raw
```

O preparo gera `data/observatorio.json`. O arquivo reúne o limite, as coordenadas
e o código da estação, as observações válidas e a proveniência, incluindo o nome
do CSV interno, o URL oficial e o SHA-256 dos arquivos. O app usa uma estação por
preparo. Para ampliar o recorte, passe, por exemplo, `--anos 2024 2025`. Após
reprocessar, atualize o app no navegador.

## Fontes e limites de interpretação

| Fonte | Recorte | Uso |
| --- | --- | --- |
| [INMET](https://portal.inmet.gov.br/dadoshistoricos/) | Arquivo anual da estação automática A728, piloto 2024 | Precipitação horária observada, em milímetros, com horários UTC |
| [IBGE](https://www.ibge.gov.br/cidades-e-estados/sp/sao-jose-dos-campos.html) | Censo 2022 e área de 2025 | População residente e extensão territorial |
| [Malhas IBGE](https://servicodados.ibge.gov.br/api/v3/malhas/municipios/3549904?formato=application%2Fvnd.geo%2Bjson&qualidade=intermediaria) | Município 3549904, geometria simplificada, ano da malha ausente na resposta | Limite para visualização |
| [Cemaden](https://www2.cemaden.gov.br/mapainterativo/) | Leituras com fim em 01/12/2026 UTC | Recorte fixo de acumulados em estações locais. Série mensal completa disponível via exportação manual |
| [SGB/CPRM](https://geoportal.sgb.gov.br/server/rest/services/gestaoterritorial/inundacao/FeatureServer/0) | Camada municipal de inundação, ano 2019 no serviço | Polígonos simplificados com classes oficiais baixa, média e alta. A carta municipal de 2015 é uma publicação distinta |

Os dados automáticos do INMET são brutos. Valores negativos, vazios ou ilegíveis
são tratados como ausentes. Duplicatas coincidentes contam uma vez. Medições
válidas conflitantes deixam a hora ausente. Um dia é completo com 24 horas
válidas em UTC. Um mês exige todos os dias civis do mês completos e selecionados.
O total do período exige todos os dias selecionados completos. Os marcadores
em cruz no gráfico indicam lacunas ou janelas mensais parciais. Um valor zero
permanece uma observação válida. Um ano isolado caracteriza o recorte observado.

## Organização

- `app.py` contém o mapa, o painel do observatório e as fontes.
- `geoclima.py` baixa e valida os insumos, prepara o arquivo local e calcula agregações.
- `dados_atlas.py` prepara o recorte do Cemaden e a camada oficial do SGB.
- `python camadas_sp.py --inundacao` atualiza `data/inundacao_sp_sgb.zip` com os
  polígonos paulistas do serviço oficial do SGB. O mapa consulta a cópia local
  por município e exibe as classes oficiais, com geometria simplificada.
- `python camadas_sp.py --carta-canas data/raw/sig_canas_sp_suscet.zip` prepara
  a camada de inundação da [carta de Canas](https://rigeo.sgb.gov.br/handle/doc/21265)
  a partir do pacote de dados vetoriais do SGB/IPT, de 2018, na escala 1:25.000.
- `data/` guarda a malha e a série preparada. `data/raw/` aceita arquivos originais.

## Próximas sessões, 3–5 horas por semana

1. **Validar o recorte inicial.** Abrir o atlas, carregar 2024 e conferir um dia
   completo e uma lacuna com o CSV original.
2. **Trazer uma estação local.** No Mapa Interativo do Cemaden, selecionar SP e
   São José dos Campos, baixar um mês e conferir cabeçalhos, unidade, frequência
   e coordenadas. Implementar a ingestão usando esse arquivo como referência.
3. **Validar a camada do atlas.** Ler a carta e a nota técnica do SGB e
   comparar o recorte do serviço com o detalhamento da cartografia original.
