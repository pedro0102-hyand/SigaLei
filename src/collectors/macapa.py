import hashlib
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, unquote
from bs4 import BeautifulSoup
from src.database.db import Database
from src.extractors.pdf_extractor import extract_pdf_text
from src.utils.http_client import HttpClient
from src.utils.normalization import (
    normalize_date,
    calculate_sha256,
    get_collection_timestamp,
    identify_edition_type,
)

class MacapaCollector:

    BASE_URL = "https://macapa.ap.gov.br/diarios-oficiais/"
    LIVEWIRE_URL = "https://macapa.ap.gov.br/livewire/update"
    SOURCE_NAME = "macapa"

    def __init__(self, http_client=None, download_dir="data/pdfs/macapa", database=None,request_delay=0.5,):
        self.http = http_client or HttpClient()
        self.http_client = self.http
        self.client = self.http
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.database = database or Database()
        self.request_delay = request_delay

    def get_initial_snapshot(self) -> str:
       
        response = self.http.get(self.BASE_URL)
        soup = BeautifulSoup(response.text, "html.parser")
        snapshot_elements = soup.select("[wire\\:snapshot]")

        for element in snapshot_elements:
            snapshot = element.get("wire:snapshot")

            if not snapshot:
                continue

            try:
                import json

                snapshot_data = json.loads(snapshot)

                component_name = (
                    snapshot_data
                    .get("memo", {})
                    .get("name")
                )

                if component_name == "official-diaries":
                    return snapshot

            except (ValueError, TypeError):
                continue

        raise RuntimeError(
            "Não foi possível encontrar o snapshot "
            "do componente official-diaries."
        )

    def search_diaries(
        self,
        snapshot: str,
        start_date: str,
        end_date: str,
    ) -> dict:
    
        import json

        datetime.strptime(start_date, "%Y-%m-%d")
        datetime.strptime(end_date, "%Y-%m-%d")

        if start_date > end_date:
            raise ValueError("A data inicial não pode ser posterior à data final.")

        payload = {
            "components": [
                {
                    "snapshot": snapshot,
                    "calls": [
                        {
                            "path": "",
                            "method": "search",
                            "params": [],
                        }
                    ],
                    "updates": {
                        "initialDate": start_date,
                        "finalDate": end_date,
                    },
                }
            ]
        }

        response = self.http.post(
            self.LIVEWIRE_URL,
            json=payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Referer": self.BASE_URL,
                "X-Livewire": "true",
            },
        )
        return response.json()

    def parse_search_response(self, response_data: dict) -> dict:
      
        import json
        components = response_data.get("components", [])
        if not components:
            raise ValueError("Resposta do Livewire sem componentes.")
        component = components[0]
        snapshot = component.get("snapshot")
        if not snapshot:
            raise ValueError("Snapshot ausente na resposta do Livewire.")

        try:
            snapshot_data = json.loads(snapshot)
        except (ValueError, TypeError) as error:
            raise ValueError("Não foi possível interpretar o snapshot.") from error
        data = snapshot_data.get("data", {})

        required_fields = [
            "searchResults",
            "page",
            "perPage",
            "totalPages",
        ]

        missing_fields = [
            field
            for field in required_fields
            if field not in data
        ]

        if missing_fields:
            raise ValueError(
                "Campos ausentes no snapshot: "
                + ", ".join(missing_fields)
            )

        results = data["searchResults"]

        if results is None:
            results = []

        if not isinstance(results, list):
            raise ValueError("O campo searchResults não possui formato de lista.")

        normalized_raw_results = []

        def extract_editions(items):
            """
            Percorre recursivamente a estrutura retornada pelo Livewire,
            extraindo somente os dicionários que representam edições.
            """

            if isinstance(items, dict):
                required_fields = ("id", "date", "title", "link")

                if all(items.get(field) for field in required_fields):
                    normalized_raw_results.append(items)

                return

            if isinstance(items, list):
                for item in items:
                    extract_editions(item)

        extract_editions(results)

        if results and not normalized_raw_results:
            raise ValueError(
                "Nenhuma edição válida foi encontrada em searchResults. "
                "A estrutura retornada pelo Livewire mudou."
            )

        results = normalized_raw_results

        page = int(data["page"])
        per_page = int(data["perPage"])
        total_pages = int(data["totalPages"])

        if page < 1:
            raise ValueError("Número de página inválido.")

        if per_page < 1:
            raise ValueError("Quantidade de resultados por página inválida.")

        if total_pages < 0:
            raise ValueError("Quantidade total de páginas inválida.")

        normalized_results = []

        for index, result in enumerate(results):
            if not isinstance(result, dict):
                print(index, type(result).__name__, repr(result)[:300])
                raise ValueError("Resultado da pesquisa possui formato inválido.")

            required_result_fields = [
                "id",
                "date",
                "title",
                "link",
            ]

            missing_result_fields = [
                field
                for field in required_result_fields
                if not result.get(field)
            ]

            if missing_result_fields:
                raise ValueError(
                    "Resultado incompleto. Campos ausentes: "
                    + ", ".join(missing_result_fields)
                )

            normalized_results.append(result)

        return {
            "snapshot": snapshot,
            "results": normalized_results,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
        }

    def next_page(self, snapshot: str) -> dict:

        payload = {
            "components": [
                {
                    "snapshot": snapshot,
                    "calls": [
                        {
                            "path": "",
                            "method": "nextPage",
                            "params": [],
                        }
                    ],
                    "updates": {},
                }
            ]
        }

        response = self.http.post(
            self.LIVEWIRE_URL,
            json=payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Referer": self.BASE_URL,
                "X-Livewire": "true",
            },
        )
        return response.json()

    def collect_all_pages(
        self,
        start_date: str,
        end_date: str,
    ) -> list[dict]:
     
        snapshot = self.get_initial_snapshot()
        response_data = self.search_diaries(snapshot=snapshot, start_date=start_date, end_date=end_date,)
        page_data = self.parse_search_response(response_data)
        snapshot = page_data["snapshot"]
        all_results = list(page_data["results"])
        total_pages = page_data["total_pages"]
        current_page = page_data["page"]

        if total_pages == 0:
            if all_results:
                raise RuntimeError(
                    "A pesquisa retornou resultados, "
                    "mas informou zero páginas."
                )

            return []

        if current_page < 1 or current_page > total_pages:
            raise RuntimeError("A página inicial retornada é inválida.")
        while current_page < total_pages:
            previous_page = current_page
            time.sleep(self.request_delay)
            response_data = self.next_page(snapshot)
            page_data = self.parse_search_response(response_data)
            current_page = page_data["page"]

            if current_page != previous_page + 1:
                raise RuntimeError(
                    "Erro na paginação: a página retornada "
                    "não corresponde à próxima página esperada."
                )

            if page_data["total_pages"] != total_pages:
                raise RuntimeError("A quantidade total de páginas mudou durante a coleta.")
            snapshot = page_data["snapshot"]
            page_results = page_data["results"]

            if not page_results:
                raise RuntimeError(f"A página {current_page} não retornou resultados.")
            all_results.extend(page_results)

        if total_pages > 0 and not all_results:
            raise RuntimeError(
                "A pesquisa informou páginas disponíveis, "
                "mas nenhum resultado foi encontrado."
            )
        return all_results

    def prepare_metadata(self, edition: dict) -> dict:
    
        publication_date = normalize_date(edition["date"])
        edition_number = str(edition["id"])
        original_url = edition["link"].strip()

        if not original_url.startswith("https://"):
            raise ValueError(f"URL oficial inválida: {original_url}")

        return {
            "source": self.SOURCE_NAME,
            "publication_date": publication_date,
            "edition_number": edition_number,
            "edition_type": "não identificado",
            "original_url": original_url,
            "title": edition["title"],
        }


    def download_pdf(self, url: str) -> bytes:
      
        response = self.http.get(url)
        content = response.content

        if not content:
            raise ValueError(f"O arquivo baixado está vazio: {url}")

        if not content.startswith(b"%PDF-"):
            raise ValueError(f"O conteúdo retornado não parece ser um PDF: {url}")
        return content

    def save_pdf(
        self,
        pdf_content: bytes,
        original_url: str,
        content_hash: str,
    ) -> Path:
    
        original_filename = Path(unquote(urlparse(original_url).path)).name

        safe_filename = re.sub(
            r"[^a-zA-Z0-9._-]",
            "_",
            original_filename,
        )

        if not safe_filename.lower().endswith(".pdf"):
            safe_filename += ".pdf"

        file_path = self.download_dir / (f"{content_hash[:12]}_{safe_filename}")

        if not file_path.exists():
            file_path.write_bytes(pdf_content)
        return file_path


    def process_edition(self, edition: dict) -> dict:
    
        metadata = self.prepare_metadata(edition)
        pdf_content = self.download_pdf(metadata["original_url"])
        content_hash = calculate_sha256(pdf_content)
        pdf_path = self.save_pdf(pdf_content=pdf_content, original_url=metadata["original_url"],content_hash=content_hash,)
        full_text = extract_pdf_text(pdf_content)
        edition_type = identify_edition_type(full_text)

        return {
            **metadata,
            "edition_type": edition_type,
            "full_text": full_text,
            "collected_at": get_collection_timestamp(),
            "content_hash": content_hash,
            "pdf_path": str(pdf_path),
            "text_length": len(full_text.strip()),
        }

    def save_edition(self, edition: dict) -> bool:
     
        return self.database.insert_edition(
            source=edition["source"],
            publication_date=edition["publication_date"],
            edition_number=edition["edition_number"],
            edition_type=edition["edition_type"],
            original_url=edition["original_url"],
            full_text=edition["full_text"],
            collected_at=edition["collected_at"],
            content_hash=edition["content_hash"],
        )

    def collect(
        self,
        start_date: str,
        end_date: str,
    ) -> dict:
        """
        Executa o fluxo completo de coleta de Macapá.

        Retorna um relatório com:
        - Edições encontradas;
        - Edições processadas;
        - Edições inseridas no banco;
        - Falhas de processamento;
        - Duplicatas identificadas.
        """

        datetime.strptime(start_date, "%Y-%m-%d")
        datetime.strptime(end_date, "%Y-%m-%d")

        if start_date > end_date:
            raise ValueError("A data inicial não pode ser posterior à data final.")
        editions = self.collect_all_pages(start_date=start_date, end_date=end_date,)

        report = {
            "source": self.SOURCE_NAME,
            "start_date": start_date,
            "end_date": end_date,
            "found": len(editions),
            "processed": 0,
            "inserted": 0,
            "duplicates": 0,
            "failed": 0,
            "failures": [],
            "processed_editions": [],
        }

        seen_urls = set()
        seen_hashes = set()

        for edition in editions:
            url = edition.get("link")

            if url in seen_urls:
                report["duplicates"] += 1
                continue

            seen_urls.add(url)

            try:
                processed = self.process_edition(edition)
                report["processed"] += 1
                if processed["content_hash"] in seen_hashes:
                    report["duplicates"] += 1
                else:
                    seen_hashes.add(processed["content_hash"])
                inserted = self.save_edition(processed)

                if inserted:
                    report["inserted"] += 1
                else:
                    report["duplicates"] += 1

                report["processed_editions"].append({
                    "edition_number": processed["edition_number"],
                    "publication_date": processed["publication_date"],
                    "original_url": processed["original_url"],
                    "content_hash": processed["content_hash"],
                    "pdf_path": processed["pdf_path"],
                    "text_length": processed["text_length"],
                    "edition_type": processed["edition_type"],
                    "inserted": inserted,
                })

            except Exception as error:
                report["failed"] += 1
                report["failures"].append({
                    "edition_id": edition.get("id"),
                    "date": edition.get("date"),
                    "url": url,
                    "error": str(error),
                })
        return report

    def close(self) -> None:
        self.http.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()






