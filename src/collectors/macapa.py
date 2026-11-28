import json
from bs4 import BeautifulSoup
from src.utils.http_client import HttpClient

class MacapaCollector:
    
    PAGE_URL = "https://macapa.ap.gov.br/diarios-oficiais/" # URL da página de diários oficiais de Macapá
    UPDATE_URL = "https://macapa.ap.gov.br/livewire/update" # URL para enviar atualizações via Livewire

    def __init__(self):
        self.http = HttpClient(timeout = 30)

    def get_initial_snapshot(self) -> str:
        # Acessa a página e obtém o snapshot do componente Livewire.
        response = self.http.get(self.PAGE_URL)
        soup = BeautifulSoup(response.text, "html.parser")
        components = soup.find_all(attrs={"wire:snapshot": True})

        # Procura pelo componente "official-diaries" e retorna seu snapshot.
        for component in components:
            snapshot = component.get("wire:snapshot")
            try:
                snapshot_data = json.loads(snapshot)
            except json.JSONDecodeError:
                continue
            component_name = snapshot_data.get("memo", {}).get("name")
            if component_name == "official-diaries":
                return snapshot
        raise RuntimeError("Componente official-diaries não encontrado na página.")

    def close(self):
        self.http.close()

    # Pesquisa os diários oficiais dentro de um intervalo de datas. As datas devem estar no formato YYYY-MM-DD.
    def search_diaries(self, snapshot: str, start_date: str, end_date: str) -> dict:
        
        
        payload = {
            "components": [
                {
                    "calls": [
                        {
                            "path": "",
                            "method": "search",
                            "params": []
                        }
                    ],
                    "snapshot": snapshot,
                    "updates": {
                        "initialDate": start_date,
                        "finalDate": end_date
                    }
                }
            ]
        }
        response = self.http.post(self.UPDATE_URL, json = payload)
        return response.json()



