
# Coletor de Diários Oficiais Municipais

Projeto desenvolvido para coletar, extrair e validar os diários oficiais dos municípios de Macapá (AP) e Fortaleza (CE), considerando o período de 30/09/2026 a 28/11/2026, inclusive (60 dias).

## Resultados

Foram coletadas e armazenadas **79 edições**:

| Fonte | Edições |
|---|---:|
| Macapá (AP) | 38 |
| Fortaleza (CE) | 41 |
| **Total** | **79** |

A entrega utiliza CSV, com os metadados e o texto integral extraído de cada documento. O SQLite é utilizado internamente durante a coleta e validação.

## Como executar

Requer Python 3.12 ou superior. Para páginas que necessitam de OCR, também é necessário instalar o Tesseract OCR e os dados de idioma português (`por`).

```bash
# Criar e ativar o ambiente virtual
python -m venv .venv
source .venv/bin/activate

# Instalar dependências
pip install -r requirements.txt

# Coletar as duas fontes no intervalo desejado
python -m scripts.collect --source both \
  --start-date 2026-09-30 --end-date 2026-11-28

# Exportar os dados para CSV
python -m scripts.csv_exports --source both

# Verificar os dados
python -m scripts.verify --source macapa \
  --start-date 2026-09-30 --end-date 2026-11-28

python -m scripts.verify --source fortaleza \
  --start-date 2026-09-30 --end-date 2026-11-28

# Executar os testes
pytest -q
```

Os arquivos CSV são gerados em `data/exports/`. O banco SQLite e os PDFs baixados são mantidos localmente e não fazem parte do repositório.

## Investigação das fontes

**Macapá:** o portal disponibiliza a consulta por intervalo de datas por meio de uma requisição Livewire (`/livewire/update`). A coleta utiliza a operação de pesquisa do componente de diários oficiais e considera os resultados da paginação.

**Fortaleza:** o portal disponibiliza uma API de consulta por ano e mês, com paginação. Os PDFs são obtidos pelo endpoint de conteúdo dos documentos (`/api/nodes/{id}/content`).

A completude foi conferida por comparação com as listagens oficiais das duas fontes para o período: 38 registros em Macapá e 41 em Fortaleza.

## Extração e classificação

A extração utiliza PyMuPDF para obter o texto dos PDFs. Quando uma página não apresenta texto extraível, é utilizado OCR com Tesseract e idioma português.

A classificação considera indicadores encontrados no nome do arquivo e no cabeçalho do documento. Quando não há evidência suficiente, o tipo permanece como `não identificado`, evitando classificações especulativas.

Em Macapá, 4 edições foram identificadas como `normal` e 34 permaneceram como `não identificado`. Em Fortaleza, as 41 edições permaneceram como `não identificado`, pois não foram encontrados indicadores confiáveis no nome dos arquivos ou nos cabeçalhos.

## Validação e limitações

O verificador analisa campos obrigatórios, datas, URLs, duplicidades, textos vazios ou suspeitos, hashes e existência dos PDFs. Na execução final, as duas fontes foram aprovadas. Fortaleza apresentou dois pares de hashes repetidos: os arquivos possuem conteúdo idêntico, mas URLs distintas no portal; por isso, foram preservados como registros separados.

A verificação de texto utiliza critérios automatizados e não garante, por si só, a legibilidade semântica de todas as páginas. O OCR também pode apresentar erros em documentos digitalizados ou de baixa qualidade.

Os pontos mais frágeis são a estrutura dinâmica do payload Livewire de Macapá e os campos e endpoints da API de Fortaleza. Alterações nesses mecanismos podem interromper a coleta.

Com mais tempo, seria possível aprimorar a validação visual dos PDFs, revisar manualmente os tipos não identificados e ampliar e melhorar os testes automatizados específicos de Fortaleza.

## Uso de inteligência artificial

ChatGPT foi utilizado como apoio na investigação das fontes, estruturação do projeto, implementação, depuração e revisão. As decisões finais foram conferidas por meio da execução do código, comparação com as listagens oficiais e validação dos dados coletados. Classificações sem evidência suficiente foram mantidas como não identificadas.
