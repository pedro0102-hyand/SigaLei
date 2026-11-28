import json
from unittest.mock import Mock
import pytest
from src.collectors.macapa import MacapaCollector

def test_macapa_collector_initialization():

    collector = MacapaCollector()
    assert collector.PAGE_URL == ("https://macapa.ap.gov.br/diarios-oficiais/")
    assert collector.UPDATE_URL == ("https://macapa.ap.gov.br/livewire/update")
    assert collector.http is not None
    collector.close()

def test_get_initial_snapshot():
 

    collector = MacapaCollector()

    # Snapshot fictício semelhante ao retornado pelo Livewire.
    snapshot = (
        '{"data": {}, "memo": {"name": "official-diaries"}}'
    )

    # HTML simulado contendo o atributo wire:snapshot.
    html = f"""
    <html>
        <body>
            <div wire:id="123" wire:snapshot='{snapshot}'>
                Conteúdo do componente
            </div>
        </body>
    </html>
    """

    # Simula a resposta HTTP sem acessar o site real.
    fake_response = Mock()
    fake_response.text = html
    collector.http.get = Mock(return_value=fake_response)
    result = collector.get_initial_snapshot()
    assert result == snapshot

    # Verifica se a página correta foi acessada.
    collector.http.get.assert_called_once_with(collector.PAGE_URL)
    collector.close()


def test_snapshot_component_not_found():
    
    collector = MacapaCollector()

    # HTML simulado sem qualquer componente Livewire.
    html = """
    <html>
        <body>
            <div>Componente não encontrado</div>
        </body>
    </html>
    """

    fake_response = Mock()
    fake_response.text = html
    collector.http.get = Mock(return_value=fake_response)

    # Espera que o método informe a ausência do componente.
    with pytest.raises(RuntimeError):
        collector.get_initial_snapshot()
    collector.close()


def test_search_diaries():

    collector = MacapaCollector()
    snapshot = ('{"data": {}, "memo": {"name": "official-diaries"}}')

    # Simula uma resposta JSON do servidor.
    fake_response = Mock()
    fake_response.json.return_value = {"components": []}
    collector.http.post = Mock(return_value=fake_response)

    # Executa a pesquisa para um intervalo de datas.
    result = collector.search_diaries(snapshot=snapshot, start_date="2026-10-01",end_date="2026-11-28")
    assert result == {"components": []}
    collector.http.post.assert_called_once()
    call_args = collector.http.post.call_args

    # Verifica se a requisição foi enviada ao endpoint correto.
    assert call_args.args[0] == collector.UPDATE_URL

    # Recupera o payload enviado na requisição.
    payload = call_args.kwargs["json"]
    component = payload["components"][0]

    assert component["snapshot"] == snapshot
    assert component["calls"][0]["method"] == "search"
    assert component["updates"]["initialDate"] == "2026-10-01"
    assert component["updates"]["finalDate"] == "2026-11-28"
    collector.close()

def test_parse_search_response():
  

    collector = MacapaCollector()

    # Simula o estado interno do componente após a pesquisa.
    state = {
        "searchResults": [
            {
                "id": "5293",
                "date": "19/05/2026",
                "title": "DIÁRIO OFICIAL Nº: 5293-19/05/2026",
                "link": "https://example.com/diario.pdf"
            }
        ],
        "page": 1,
        "perPage": 15,
        "totalPages": 4
    }

    # Simula o snapshot atualizado retornado pelo Livewire.
    snapshot = json.dumps({
        "data": state,
        "memo": {
            "name": "official-diaries"
        }
    })

    # Estrutura simulada da resposta do servidor.
    response_data = {
        "components": [
            {
                "snapshot": snapshot,
                "effects": {}
            }
        ]
    }

    # Executa a interpretação da resposta.
    result = collector.parse_search_response(response_data)
    assert result["page"] == 1
    assert result["per_page"] == 15
    assert result["total_pages"] == 4

    # Verifica se o resultado da pesquisa foi recuperado.
    assert result["results"][0]["id"] == "5293"

    # Verifica se o snapshot atualizado foi preservado.
    assert result["snapshot"] == snapshot
    collector.close()

def test_parse_search_response_without_components():
  
    collector = MacapaCollector()

    # Simula uma resposta vazia.
    response_data = {}
    with pytest.raises(ValueError):
        collector.parse_search_response(response_data)
    collector.close()

def test_parse_search_response_missing_fields():
 
    collector = MacapaCollector()

    snapshot = json.dumps({
        "data": {
            "searchResults": [],
            "page": 1
        }
    })

    response_data = {
        "components": [
            {
                "snapshot": snapshot
            }
        ]
    }

    with pytest.raises(ValueError):
        collector.parse_search_response(response_data)
    collector.close()

def test_next_page():
   

    collector = MacapaCollector()

    # Snapshot fictício da página atual.
    snapshot = (
        '{"data": {}, "memo": {"name": "official-diaries"}}'
    )

    # Simula a resposta JSON do servidor.
    fake_response = Mock()
    fake_response.json.return_value = {
        "components": []
    }

    collector.http.post = Mock(return_value=fake_response)

    # Solicita a próxima página.
    result = collector.next_page(snapshot)
    assert result == {"components": []}
    collector.http.post.assert_called_once()

    call_args = collector.http.post.call_args

    # Verifica se a requisição foi enviada ao endpoint correto.
    assert call_args.args[0] == collector.UPDATE_URL
    payload = call_args.kwargs["json"]
    component = payload["components"][0]
    assert component["snapshot"] == snapshot
    assert component["calls"][0]["method"] == "nextPage"
    assert component["updates"] == {}
    collector.close()



