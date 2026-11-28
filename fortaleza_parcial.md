## Coletor — Fortaleza (CE)

### 1. Fonte e estratégia de coleta

A coleta utiliza o portal do Diário Oficial do Município de Fortaleza:

- **Portal:** https://diariooficial.fortaleza.ce.gov.br/
- **Endpoint de pesquisa:** `POST /api/search`
- **Endpoint de download:** `GET /api/nodes/{id}/content`

O portal disponibiliza filtros por ano, mês e número do Diário Oficial. A implementação realiza consultas mensais, interpreta os registros retornados pela API e percorre a paginação conforme os indicadores de disponibilidade de resultados (`hasMoreItems`).

Foi adotado um intervalo de espera de 5 segundos entre consultas, respeitando o intervalo informado pelo próprio serviço.

### 2. Processamento e armazenamento

Para cada documento identificado, o coletor:

1. Obtém os metadados disponibilizados pelo portal, incluindo número da edição, data de publicação, identificador e nome do arquivo.
2. Realiza o download do PDF por meio do identificador do documento.
3. Calcula o hash SHA-256 do arquivo.
4. Extrai o conteúdo textual utilizando PyMuPDF.
5. Utiliza OCR com Tesseract (idioma português) como alternativa quando uma página não apresenta texto selecionável.
6. Registra os dados no banco SQLite.

Os registros incluem fonte, data de publicação, número da edição, tipo, URL original, texto integral, data e hora da coleta e hash do documento.

O tipo da edição é armazenado como `não identificado` quando essa informação não está disponível de maneira confiável nos metadados ou no conteúdo do documento.

### 3. Resultado da coleta

**Intervalo analisado:** 30/09/2026 a 28/11/2026.

| Indicador | Resultado |
|---|---:|
| Edições encontradas | 41 |
| Documentos processados | 41 |
| Registros inseridos | 41 |
| Duplicatas de URL | 0 |
| Falhas de processamento | 0 |

A quantidade coletada foi confrontada com os registros disponibilizados pelo portal para os meses abrangidos pelo intervalo: uma edição em setembro, 20 em outubro e 20 em novembro, totalizando 41 registros.

### 4. Verificação de integridade

Comando utilizado:

```bash
python -m scripts.verify --source fortaleza --start-date 2026-09-30 --end-date 2026-11-28
```

Resultado:

- 41 edições verificadas;
- Nenhum texto vazio ou suspeito;
- Nenhum campo obrigatório ausente;
- Nenhuma data ou URL inválida;
- Nenhuma URL duplicada;
- Nenhum PDF ausente;
- Dois pares de hashes repetidos.

A verificação foi aprovada. Os hashes repetidos correspondem a dois pares de arquivos com conteúdo binário idêntico, mas cadastrados pelo portal com identificadores e nomes distintos. Os quatro registros foram preservados para manter a correspondência com os documentos disponibilizados pela fonte.

### 5. Limitações e pontos de atenção

- O portal não disponibiliza uma classificação confiável do tipo de edição; por isso, o campo pode permanecer como `não identificado`.
- A extração por OCR está sujeita a erros de reconhecimento, especialmente em documentos digitalizados.
- A implementação depende da estrutura e dos campos retornados pela API do portal, que podem sofrer alterações.
- A paginação, os metadados e o endpoint de download são pontos que exigem atenção em futuras manutenções.

### 6. Situação

**Concluído:** coleta do intervalo, download dos documentos, extração textual, armazenamento no SQLite e verificação de integridade.

**Pendente:** consolidação desta documentação com a seção de Macapá no README definitivo do projeto.