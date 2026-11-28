import json
import pytest
from unittest.mock import Mock
from src.collectors.macapa import MacapaCollector


PDF_CONTENT = b"%PDF-1.4\nconteudo de teste"


def make_snapshot(
    results=None,
    page=1,
    per_page=15,
    total_pages=1,
):
    return json.dumps({
        "data": {
            "searchResults": results or [],
            "page": page,
            "perPage": per_page,
            "totalPages": total_pages,
        },
        "memo": {
            "name": "official-diaries",
        },
    })


def make_response(results=None, **kwargs):
    return {
        "components": [
            {
                "snapshot": make_snapshot(
                    results=results,
                    **kwargs,
                )
            }
        ]
    }


def make_edition(
    edition_id="5423",
    date="27/11/2026",
    title="DIÁRIO OFICIAL Nº: 5423-27/11/2026",
    link=(
        "https://macapa.ap.gov.br/portal/wp-content/uploads/"
        "2026/11/Diario-Oficial-5423-27.11.2026.pdf"
    ),
):
    return {
        "id": edition_id,
        "date": date,
        "title": title,
        "link": link,
    }


class FakeResponse:
    def __init__(
        self,
        text="",
        json_data=None,
        content=b"",
    ):
        self.text = text
        self._json_data = json_data
        self.content = content

    def json(self):
        return self._json_data

    def raise_for_status(self):
        return None


class FakeHttpClient:
    def __init__(self):
        self.get_responses = []
        self.post_responses = []

        self.get_calls = []
        self.post_calls = []

    def get(self, url, **kwargs):
        self.get_calls.append((url, kwargs))

        if not self.get_responses:
            raise RuntimeError("Nenhuma resposta GET configurada.")

        return self.get_responses.pop(0)

    def post(self, url, **kwargs):
        self.post_calls.append((url, kwargs))

        if not self.post_responses:
            raise RuntimeError("Nenhuma resposta POST configurada.")

        return self.post_responses.pop(0)

    def close(self):
        pass


class FakeDatabase:
    def __init__(self):
        self.inserted = []

    def insert_edition(self, **kwargs):
        self.inserted.append(kwargs)
        return True


@pytest.fixture
def collector(tmp_path):
    http = FakeHttpClient()
    database = FakeDatabase()

    instance = MacapaCollector(
        http_client=http,
        database=database,
        download_dir=tmp_path / "pdfs",
        request_delay=0,
    )

    return instance


# ---------------------------------------------------------
# INICIALIZAÇÃO
# ---------------------------------------------------------

def test_collector_initialization(tmp_path):
    http = FakeHttpClient()
    database = FakeDatabase()

    collector = MacapaCollector(
        http_client=http,
        database=database,
        download_dir=tmp_path / "pdfs",
    )

    assert collector.http is http
    assert collector.database is database
    assert collector.download_dir.exists()


# ---------------------------------------------------------
# SNAPSHOT
# ---------------------------------------------------------

def test_get_initial_snapshot(collector):
    snapshot = make_snapshot()

    html = f"""
    <div
        wire:id="123"
        wire:snapshot='{snapshot}'
    ></div>
    """

    collector.http.get_responses.append(
        FakeResponse(text=html)
    )

    result = collector.get_initial_snapshot()

    assert result == snapshot
    assert len(collector.http.get_calls) == 1


def test_get_initial_snapshot_without_component(collector):
    collector.http.get_responses.append(
        FakeResponse(text="<html><body></body></html>")
    )

    with pytest.raises(RuntimeError):
        collector.get_initial_snapshot()


# ---------------------------------------------------------
# PESQUISA
# ---------------------------------------------------------

def test_search_diaries_payload(collector):
    collector.http.post_responses.append(
        FakeResponse(
            json_data=make_response(
                [make_edition()]
            )
        )
    )

    result = collector.search_diaries(
        snapshot=make_snapshot(),
        start_date="2026-11-01",
        end_date="2026-11-28",
    )

    assert "components" in result

    call = collector.http.post_calls[0]

    payload = call[1]["json"]

    component = payload["components"][0]

    assert component["calls"][0]["method"] == "search"

    assert component["updates"]["initialDate"] == "2026-11-01"
    assert component["updates"]["finalDate"] == "2026-11-28"


def test_search_diaries_rejects_invalid_interval(collector):
    with pytest.raises(ValueError):
        collector.search_diaries(
            snapshot=make_snapshot(),
            start_date="2026-11-28",
            end_date="2026-11-01",
        )


# ---------------------------------------------------------
# INTERPRETAÇÃO DA RESPOSTA
# ---------------------------------------------------------

def test_parse_search_response(collector):
    edition = make_edition()

    response = make_response(
        [edition],
        page=1,
        per_page=15,
        total_pages=2,
    )

    result = collector.parse_search_response(response)

    assert result["results"] == [edition]
    assert result["page"] == 1
    assert result["per_page"] == 15
    assert result["total_pages"] == 2
    assert result["snapshot"]


def test_parse_search_response_without_components(collector):
    with pytest.raises(ValueError):
        collector.parse_search_response({})


def test_parse_search_response_without_snapshot(collector):
    response = {
        "components": [
            {}
        ]
    }

    with pytest.raises(ValueError):
        collector.parse_search_response(response)


def test_parse_search_response_without_required_fields(collector):
    response = {
        "components": [
            {
                "snapshot": json.dumps({
                    "data": {
                        "searchResults": [],
                    }
                })
            }
        ]
    }

    with pytest.raises(ValueError):
        collector.parse_search_response(response)


def test_parse_search_response_with_invalid_result(collector):
    response = make_response([
        {
            "id": "5423",
            "date": "27/11/2026",
        }
    ])

    with pytest.raises(ValueError):
        collector.parse_search_response(response)


# ---------------------------------------------------------
# PAGINAÇÃO
# ---------------------------------------------------------

def test_next_page_payload(collector):
    collector.http.post_responses.append(
        FakeResponse(
            json_data=make_response(
                [make_edition()],
                page=2,
                total_pages=2,
            )
        )
    )

    collector.next_page(make_snapshot())

    payload = collector.http.post_calls[0][1]["json"]

    assert payload["components"][0]["calls"][0]["method"] == "nextPage"


def test_collect_all_pages_single_page(collector):
    edition = make_edition()

    collector.get_initial_snapshot = Mock(
        return_value=make_snapshot()
    )

    collector.search_diaries = Mock(
        return_value=make_response(
            [edition],
            page=1,
            total_pages=1,
        )
    )

    collector.next_page = Mock()

    results = collector.collect_all_pages(
        "2026-11-01",
        "2026-11-28",
    )

    assert results == [edition]
    collector.next_page.assert_not_called()


def test_collect_all_pages_multiple_pages(collector):
    edition_1 = make_edition(edition_id="5423")

    edition_2 = make_edition(
        edition_id="5422",
        date="26/11/2026",
    )

    collector.get_initial_snapshot = Mock(
        return_value=make_snapshot()
    )

    collector.search_diaries = Mock(
        return_value=make_response(
            [edition_1],
            page=1,
            total_pages=2,
        )
    )

    collector.next_page = Mock(
        return_value=make_response(
            [edition_2],
            page=2,
            total_pages=2,
        )
    )

    results = collector.collect_all_pages(
        "2026-11-01",
        "2026-11-28",
    )

    assert len(results) == 2
    assert results[0]["id"] == "5423"
    assert results[1]["id"] == "5422"


def test_collect_all_pages_detects_pagination_error(collector):
    collector.get_initial_snapshot = Mock(
        return_value=make_snapshot()
    )

    collector.search_diaries = Mock(
        return_value=make_response(
            [make_edition()],
            page=1,
            total_pages=2,
        )
    )

    collector.next_page = Mock(
        return_value=make_response(
            [make_edition("5422")],
            page=1,
            total_pages=2,
        )
    )

    with pytest.raises(RuntimeError):
        collector.collect_all_pages(
            "2026-11-01",
            "2026-11-28",
        )


def test_collect_all_pages_empty_results(collector):
    collector.get_initial_snapshot = Mock(
        return_value=make_snapshot()
    )

    collector.search_diaries = Mock(
        return_value=make_response(
            [],
            page=1,
            total_pages=0,
        )
    )

    collector.next_page = Mock()

    results = collector.collect_all_pages(
        "2026-11-01",
        "2026-11-28",
    )

    assert results == []
    collector.next_page.assert_not_called()


# ---------------------------------------------------------
# METADADOS
# ---------------------------------------------------------

def test_prepare_metadata(collector):
    metadata = collector.prepare_metadata(
        make_edition()
    )

    assert metadata["source"] == "macapa"
    assert metadata["publication_date"] == "2026-11-27"
    assert metadata["edition_number"] == "5423"
    assert metadata["original_url"].startswith("https://")


def test_prepare_metadata_rejects_invalid_url(collector):
    edition = make_edition(
        link="http://exemplo.com/documento.pdf"
    )

    with pytest.raises(ValueError):
        collector.prepare_metadata(edition)


# ---------------------------------------------------------
# DOWNLOAD
# ---------------------------------------------------------

def test_download_pdf(collector):
    collector.http.get_responses.append(
        FakeResponse(content=PDF_CONTENT)
    )

    result = collector.download_pdf(
        "https://macapa.ap.gov.br/documento.pdf"
    )

    assert result == PDF_CONTENT


def test_download_pdf_rejects_empty_content(collector):
    collector.http.get_responses.append(
        FakeResponse(content=b"")
    )

    with pytest.raises(ValueError):
        collector.download_pdf(
            "https://macapa.ap.gov.br/documento.pdf"
        )


def test_download_pdf_rejects_non_pdf(collector):
    collector.http.get_responses.append(
        FakeResponse(content=b"<html>erro</html>")
    )

    with pytest.raises(ValueError):
        collector.download_pdf(
            "https://macapa.ap.gov.br/documento.pdf"
        )


# ---------------------------------------------------------
# SALVAMENTO LOCAL
# ---------------------------------------------------------

def test_save_pdf(collector):
    import hashlib

    content_hash = hashlib.sha256(
        PDF_CONTENT
    ).hexdigest()

    path = collector.save_pdf(
        pdf_content=PDF_CONTENT,
        original_url=(
            "https://macapa.ap.gov.br/documento.pdf"
        ),
        content_hash=content_hash,
    )

    assert path.exists()
    assert path.read_bytes() == PDF_CONTENT


# ---------------------------------------------------------
# PROCESSAMENTO
# ---------------------------------------------------------

def test_process_edition(collector, monkeypatch):
    import src.collectors.macapa as macapa_module

    collector.http.get_responses.append(
        FakeResponse(content=PDF_CONTENT)
    )

    monkeypatch.setattr(
        macapa_module,
        "extract_pdf_text",
        lambda content: "DIARIO OFICIAL DO MUNICIPIO DE MACAPA",
    )

    result = collector.process_edition(
        make_edition()
    )

    assert result["source"] == "macapa"
    assert result["publication_date"] == "2026-11-27"
    assert result["edition_number"] == "5423"
    assert result["full_text"]
    assert result["content_hash"]
    assert result["collected_at"]
    assert result["pdf_path"]


def test_process_edition_propagates_extraction_error(
    collector,
    monkeypatch,
):
    import src.collectors.macapa as macapa_module

    collector.http.get_responses.append(
        FakeResponse(content=PDF_CONTENT)
    )

    def fail_extraction(content):
        raise ValueError("Falha na extração.")

    monkeypatch.setattr(
        macapa_module,
        "extract_pdf_text",
        fail_extraction,
    )

    with pytest.raises(ValueError):
        collector.process_edition(
            make_edition()
        )


# ---------------------------------------------------------
# BANCO DE DADOS
# ---------------------------------------------------------

def test_save_edition(collector):
    edition = {
        "source": "macapa",
        "publication_date": "2026-11-27",
        "edition_number": "5423",
        "edition_type": "normal",
        "original_url": "https://macapa.ap.gov.br/documento.pdf",
        "full_text": "Texto do diário oficial.",
        "collected_at": "2026-11-28T15:00:00-03:00",
        "content_hash": "abc123",
    }

    result = collector.save_edition(edition)

    assert result is True
    assert len(collector.database.inserted) == 1
    assert collector.database.inserted[0]["edition_number"] == "5423"


# ---------------------------------------------------------
# COLETA COMPLETA
# ---------------------------------------------------------

def test_collect_success(collector, monkeypatch):
    import src.collectors.macapa as macapa_module

    editions = [
        make_edition()
    ]

    collector.collect_all_pages = Mock(
        return_value=editions
    )

    monkeypatch.setattr(
        collector,
        "process_edition",
        lambda edition: {
            "source": "macapa",
            "publication_date": "2026-11-27",
            "edition_number": "5423",
            "edition_type": "normal",
            "original_url": edition["link"],
            "full_text": "Texto de teste.",
            "collected_at": "2026-11-28T15:00:00-03:00",
            "content_hash": "abc123",
            "pdf_path": "data/pdfs/macapa/test.pdf",
            "text_length": 15,
        },
    )

    report = collector.collect(
        "2026-11-01",
        "2026-11-28",
    )

    assert report["found"] == 1
    assert report["processed"] == 1
    assert report["inserted"] == 1
    assert report["failed"] == 0
    assert len(report["processed_editions"]) == 1


def test_collect_records_processing_failure(collector):
    edition = make_edition()

    collector.collect_all_pages = Mock(
        return_value=[edition]
    )

    collector.process_edition = Mock(
        side_effect=ValueError("PDF inválido.")
    )

    report = collector.collect(
        "2026-11-01",
        "2026-11-28",
    )

    assert report["found"] == 1
    assert report["processed"] == 0
    assert report["failed"] == 1
    assert len(report["failures"]) == 1


def test_collect_rejects_invalid_interval(collector):
    with pytest.raises(ValueError):
        collector.collect(
            "2026-11-28",
            "2026-11-01",
        )






