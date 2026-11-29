# Coletor de Diário Oficial — Macapá (AP)

**Fonte:** [Diário Oficial de Macapá](https://macapa.ap.gov.br/diarios-oficiais/)

**Status:** Coletor implementado e validado parcialmente.

## 1. Investigação da fonte

O portal utiliza Laravel Livewire para realizar pesquisas sem recarregar a página. A investigação identificou o endpoint `POST /livewire/update` e o componente `official-diaries`.

A pesquisa é realizada pelo método `search`, com os campos `initialDate` e `finalDate`. Os resultados são disponibilizados em `searchResults`, contendo identificador, data, título e URL original do PDF.

A paginação utiliza o método `nextPage`. O coletor percorre as páginas disponíveis, considerando as informações de `page` e `totalPages` retornadas pelo servidor.

A implementação utiliza uma sessão HTTP para preservar os cookies e obter dinamicamente o estado necessário do componente Livewire.

## 2. Implementação realizada

O coletor de Macapá está implementado em Python e contempla:

- Inicialização da sessão e comunicação com o Livewire.
- Pesquisa por intervalo de datas.
- Navegação entre todas as páginas retornadas.
- Extração dos metadados e da URL original de cada edição.
- Download e validação dos arquivos PDF.
- Extração de texto com PyMuPDF.
- OCR com Tesseract, utilizando o idioma português (`por`), para documentos sem camada textual.
- Persistência dos dados em SQLite.

O banco armazena número da edição, data de publicação, tipo, URL original, texto completo, data e hora da coleta e hash do documento.

## 3. Resultado e validações

Na execução realizada entre **01/10/2026 e 28/11/2026**, foram registrados 37 documentos.

Inicialmente, 34 documentos não apresentavam texto extraível diretamente. Após a implementação do OCR, os 34 foram reprocessados e tiveram seus textos recuperados.

A verificação posterior apresentou:

- 37 edições no banco.
- Nenhum texto vazio.
- Nenhum texto suspeito segundo a validação implementada.
- Nenhum campo obrigatório ausente.
- Nenhuma data ou URL inválida.
- Nenhuma URL duplicada.
- Nenhum PDF correspondente ausente.

A suíte automatizada apresentou **35 testes aprovados**, sem falhas.

## 4. Pendências

- Ajustar o intervalo para contemplar integralmente os últimos 60 dias.
- Confirmar e documentar o mapeamento dos tipos normal, extra e suplemento.
- Fortalecer a comprovação de completude por meio de reconciliação independente com o acervo do portal.
- Realizar inspeção manual de amostras dos textos extraídos por OCR.
- Consolidar instruções de instalação, execução e verificação no README final do projeto.

**Observação:** a aprovação das verificações atuais demonstra a integridade dos registros armazenados, mas ainda não constitui, isoladamente, prova independente de que todas as edições publicadas no período foram encontradas.
