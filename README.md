
# Coletor de Diários Oficiais Municipais

Projeto desenvolvido para coletar, extrair e validar os diários oficiais dos municípios de Macapá (AP) e Fortaleza (CE), considerando o período de 30/09/2026 a 28/11/2026 (60 dias).

## Resultados

Foram coletadas **79 edições**:

| Fonte | Edições |
|---|---:|
| Macapá (AP) | 38 |
| Fortaleza (CE) | 41 |
| **Total** | **79** |

O formato escolhido para entrega foi CSV, por ser simples, amplamente compatível com ferramentas de análise e permitir armazenar os metadados e os textos extraídos em um único formato tabular. O SQLite é utilizado internamente durante o processamento e a validação.

## Como executar

Requer Python 3.12 ou superior. Para páginas que necessitam de OCR, também é necessário instalar o Tesseract OCR e os dados de idioma português (`por`).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m scripts.collect --source both \
  --start-date 2026-09-30 --end-date 2026-11-28

python -m scripts.csv_exports --source both

python -m scripts.verify --source macapa \
  --start-date 2026-09-30 --end-date 2026-11-28

python -m scripts.verify --source fortaleza \
  --start-date 2026-09-30 --end-date 2026-11-28

pytest -q
```

Os CSVs são gerados em `data/exports/`. O banco SQLite e os PDFs são mantidos localmente e não fazem parte do repositório.

## Estrutura do projeto

```text
.
├── README.md                     # Documentação e instruções do projeto
├── .python-version               # Versão do Python utilizada
├── requirements.txt               # Dependências Python
├── pytest.ini                     # Configuração do pytest
├── analise/
│   ├── desafio.md                 # Enunciado do desafio
│   ├── fortaleza_parcial.md       # Análise e resultados de Fortaleza
│   ├── macapa_parcial.md          # Análise e resultados de Macapá
│   └── pesquisa *.pdf             # Materiais de pesquisa das fontes
├── scripts/
│   ├── collect.py                 # Executa a coleta e gera relatórios
│   ├── csv_exports.py              # Exporta os registros do banco para CSV
│   ├── reprocess_ocr.py            # Reprocessa textos de PDFs com OCR
│   └── verify.py                   # Verifica integridade e completude dos dados
├── src/
│   ├── collectors/
│   │   ├── fortaleza.py            # Coletor do Diário Oficial de Fortaleza
│   │   └── macapa.py               # Coletor do Diário Oficial de Macapá
│   ├── database/db.py              # Criação e operações do banco SQLite
│   ├── extractors/pdf_extractor.py # Extração de texto de PDFs e OCR
│   └── utils/
│       ├── http_client.py          # Cliente HTTP compartilhado
│       └── normalization.py        # Normalização de dados e metadados
├── tests/
│   ├── test_database.py            # Testes do banco de dados
│   ├── test_http_client.py         # Testes do cliente HTTP
│   ├── test_macapa.py              # Testes do coletor de Macapá
│   └── test_pdf_extractor.py       # Testes de extração de PDFs
└── data/                           # Arquivos gerados pela coleta
    └── exports/                    # Dados estruturados em arquivos CSV
```

## Investigação das fontes e completude

**Macapá:** o portal utiliza uma consulta baseada em Livewire, por meio de requisições ao endpoint `/livewire/update`. A coleta utiliza a operação de pesquisa do componente de diários oficiais e considera a paginação dos resultados.

**Fortaleza:** o portal disponibiliza uma API de consulta por ano e mês, com paginação. Os PDFs são obtidos pelo endpoint de conteúdo dos documentos.

A completude foi verificada por reconciliação com as listagens oficiais no mesmo intervalo. Em Macapá, foram identificadas 38 edições no portal e os 38 registros correspondentes foram encontrados no banco. Em Fortaleza, foram consultadas as listagens mensais, incluindo a edição de setembro dentro do intervalo, além das edições de outubro e novembro, totalizando 41 registros. Os totais das fontes foram comparados com os registros armazenados.

## Extração e classificação

A extração utiliza PyMuPDF para obter o texto dos PDFs. Quando uma página não apresenta texto extraível, é utilizado OCR com Tesseract e idioma português.

A classificação procura indicadores no nome do arquivo e no cabeçalho dos documentos, mapeando as evidências encontradas para `normal`, `extra` ou `suplemento`. Quando não há evidência suficiente, o registro permanece como `não identificado`, sem presumir uma categoria.

Em Macapá, 4 edições foram identificadas como `normal` e 34 permaneceram como `não identificado`. Em Fortaleza, as 41 edições permaneceram como `não identificado`, pois não foram encontrados indicadores confiáveis nos nomes dos arquivos ou nos cabeçalhos.

## Validação e limitações

O verificador analisa campos obrigatórios, datas, URLs, duplicidades, textos vazios ou suspeitos, hashes e existência dos PDFs. Na execução final, as duas fontes foram aprovadas.

Fortaleza apresentou dois pares de hashes repetidos. A investigação mostrou que são arquivos com conteúdo idêntico, mas URLs distintas no portal. Os registros foram preservados porque correspondem a entradas distintas da fonte.

A verificação automatizada identifica problemas estruturais e indícios de texto incompleto, mas não garante, por si só, a legibilidade semântica de todas as páginas. O OCR também pode apresentar erros em documentos digitalizados ou de baixa qualidade.

Os pontos mais frágeis são a estrutura dinâmica do payload Livewire de Macapá e os campos e endpoints da API de Fortaleza. Alterações nesses mecanismos podem interromper a coleta.

Com mais tempo, seria possível aprimorar a validação visual dos PDFs, revisar manualmente os tipos não identificados e ampliar e melhorar os testes automatizados específicos de Fortaleza.

## Uso de inteligência artificial

ChatGPT foi utilizado como apoio na investigação das fontes, estruturação do projeto, implementação, depuração e revisão. As decisões finais foram conferidas por meio da execução do código, comparação com as listagens oficiais e validação dos dados coletados. Classificações sem evidência suficiente foram mantidas como não identificadas.