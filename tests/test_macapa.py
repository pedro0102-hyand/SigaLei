from unittest.mock import Mock
import pytest
from src.collectors.macapa import MacapaCollector

def test_macapa_collector_initialization():
    
    collector = MacapaCollector()
    assert collector.PAGE_URL == ("https://macapa.ap.gov.br/diarios-oficiais/")
    assert collector.UPDATE_URL == ("https://macapa.ap.gov.br/livewire/update")
    collector.close()

def test_get_initial_snapshot():
    collector = MacapaCollector()

    snapshot = (
        '{"data": {}, "memo": {"name": "official-diaries"}}'
    )

    html = f"""
    <html>
        <body>
            <div wire:id="123" wire:snapshot='{snapshot}'>
                Conteúdo do componente
            </div>
        </body>
    </html>
    """

    fake_response = Mock()
    fake_response.text = html
    collector.http.get = Mock(return_value=fake_response)
    result = collector.get_initial_snapshot()
    assert result == snapshot
    collector.http.get.assert_called_once_with(collector.PAGE_URL)
    collector.close()


def test_snapshot_component_not_found():
    collector = MacapaCollector()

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
    with pytest.raises(RuntimeError):
        collector.get_initial_snapshot()
    collector.close()


def test_search_diaries():

    collector = MacapaCollector()
    snapshot = ('{"data": {}, "memo": {"name": "official-diaries"}}')
    fake_response = Mock()
    fake_response.json.return_value = {"components": []}
    collector.http.post = Mock(return_value = fake_response)
    result = collector.search_diaries(snapshot = snapshot, start_date = "2026-10-01", end_date = "2026-11-28")
    assert result == {"components": []}
    collector.http.post.assert_called_once()
    call_args = collector.http.post.call_args
    assert call_args.args[0] == collector.UPDATE_URL
    payload = call_args.kwargs["json"]
    component = payload["components"][0]
    assert component["snapshot"] == snapshot
    assert component["calls"][0]["method"] == "search"
    assert component["updates"]["initialDate"] == "2026-10-01"
    assert component["updates"]["finalDate"] == "2026-11-28"
    collector.close()

