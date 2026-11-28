import json
from bs4 import BeautifulSoup
from src.utils.http_client import HttpClient
class MacapaCollector:

    PAGE_URL = "https://macapa.ap.gov.br/diarios-oficiais/"  # URL da página de diários oficiais de Macapá
    UPDATE_URL = "https://macapa.ap.gov.br/livewire/update"  # URL para enviar atualizações via Livewire
     
    def __init__(self):
        self.http = HttpClient(timeout = 30)

    def close(self):
        self.http.close()

    def get_initial_snapshot(self) -> str:
     
        # Acessa a página pública do Diário Oficial.
        response = self.http.get(self.PAGE_URL)

        # Converte o HTML recebido em uma estrutura navegável.
        soup = BeautifulSoup(response.text, "html.parser")

        # Localiza os elementos HTML que possuem o atributo wire:snapshot.
        components = soup.find_all(attrs={"wire:snapshot": True})

        # Procura pelo componente "official-diaries" e retorna seu snapshot.
        for component in components:
            snapshot = component.get("wire:snapshot")
            try:
                snapshot_data = json.loads(snapshot)
            except json.JSONDecodeError:
                raise ValueError("O snapshot retornado pelo Livewire não é um JSON válido.")
                continue

            component_name = snapshot_data.get("memo", {}).get("name")
            if component_name == "official-diaries":
                return snapshot
        raise RuntimeError("Componente official-diaries não encontrado na página.")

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

        # Envia a pesquisa para o endpoint Livewire.
        response = self.http.post(self.UPDATE_URL, json = payload)
        return response.json()

    def parse_search_response(self, response_data: dict) -> dict:

        # Obtém a lista de componentes retornados pelo Livewire.
        components = response_data.get("components", [])

        if not components:
            raise ValueError("A resposta Livewire não contém componentes.")
        component = components[0]
        updated_snapshot = component.get("snapshot")

        if not updated_snapshot:
            raise ValueError("Snapshot atualizado não encontrado na resposta.")
        try:
            snapshot_data = json.loads(updated_snapshot)
        except json.JSONDecodeError as error:
            raise ValueError("O snapshot retornado pelo Livewire não é um JSON válido.") from error
        state = snapshot_data.get("data", {})

        # Define os campos necessários para processar os resultados.
        required_fields = {
            "searchResults",
            "page",
            "perPage",
            "totalPages"
        }

        # Identifica se algum campo obrigatório está ausente.
        missing_fields = required_fields - state.keys()

        if missing_fields:
            raise ValueError(f"Campos ausentes no estado Livewire: {missing_fields}")

        # Retorna uma estrutura simplificada para o restante do coletor.
        return {
            "snapshot": updated_snapshot,
            "results": state["searchResults"],
            "page": state["page"],
            "per_page": state["perPage"],
            "total_pages": state["totalPages"]
        }

    def next_page(self, snapshot: str) -> dict:
      
        # Monta a requisição para executar o método nextPage.
        payload = {
            "components": [
                {
                    "calls": [
                        {
                            "path": "",
                            "method": "nextPage",
                            "params": []
                        }
                    ],

                    # Utiliza o snapshot mais recente do componente.
                    "snapshot": snapshot,

                    # Não precisamos atualizar filtros nesta operação.
                    "updates": {}
                }
            ]
        }

        # Envia a solicitação da próxima página.
        response = self.http.post(self.UPDATE_URL, json = payload)

        # Retorna a resposta JSON para posterior interpretação.
        return response.json()




