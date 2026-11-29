import hashlib
import re
import time
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode
from src.database.db import Database
from src.extractors.pdf_extractor import extract_pdf_text
from src.utils.http_client import HttpClient

class FortalezaCollector:

    BASE_URL = "https://diariooficial.fortaleza.ce.gov.br"
    SEARCH_URL = f"{BASE_URL}/api/search"
    DOWNLOAD_URL = f"{BASE_URL}/api/nodes"
    SOURCE_NAME = "fortaleza"

    def __init__(
        self,
        http_client=None,
        download_dir="data/pdfs/fortaleza",
        database=None,
        request_delay=5.0,
        page_size=30,
    ):
        self.http = http_client or HttpClient()
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)

        self.database = database or Database()
        self.request_delay = request_delay
        self.page_size = page_size
        self.last_search_time = None

    @staticmethod
    def _validate_dates(start_date: str, end_date: str) -> None:
        datetime.strptime(start_date, "%Y-%m-%d")
        datetime.strptime(end_date, "%Y-%m-%d")

        if start_date > end_date:
            raise ValueError(
                "A data inicial não pode ser posterior à data final."
            )

    @staticmethod
    def _get_months(start_date: str, end_date: str) -> list[tuple[int, int]]:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)

        months = []
        year = start.year
        month = start.month

        while (year, month) <= (end.year, end.month):
            months.append((year, month))

            if month == 12:
                year += 1
                month = 1
            else:
                month += 1

        return months

    def _wait_before_search(self) -> None:
        if self.last_search_time is None:
            return

        elapsed = time.monotonic() - self.last_search_time
        remaining = self.request_delay - elapsed

        if remaining > 0:
            time.sleep(remaining)

    def search_diaries(
        self,
        year: int,
        month: int,
        page: int = 1,
    ) -> dict:
        self._wait_before_search()

        payload = {
            "ano": str(year),
            "mes": f"{month:02d}",
            "nrDom": None,
            "conteudo": None,
            "captcha": "",
            "page": page,
            "pageSize": self.page_size,
        }

        response = self.http.post(
            self.SEARCH_URL,
            json=payload,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "Referer": self.BASE_URL + "/",
            },
        )

        self.last_search_time = time.monotonic()

        try:
            data = response.json()
        except ValueError as error:
            raise ValueError(
                "A API de Fortaleza não retornou um JSON válido."
            ) from error

        if not isinstance(data, dict):
            raise ValueError("Resposta da pesquisa possui formato inválido.")

        return data

    @staticmethod
    def parse_search_response(response_data: dict) -> dict:
        listing = response_data.get("list")

        if not isinstance(listing, dict):
            raise ValueError(
                "Campo 'list' ausente na resposta da API de Fortaleza."
            )

        entries = listing.get("entries")
        pagination = listing.get("pagination")

        if not isinstance(entries, list):
            raise ValueError("Campo 'entries' não possui formato de lista.")

        if not isinstance(pagination, dict):
            raise ValueError("Informações de paginação ausentes.")

        normalized_entries = []

        for item in entries:
            if not isinstance(item, dict):
                continue

            entry = item.get("entry")

            if not isinstance(entry, dict):
                continue

            if entry.get("isFile") is False:
                continue

            required_fields = [
                "id",
                "name",
                "nrDiarioOficial",
                "dataPublicacao",
            ]

            missing = [
                field
                for field in required_fields
                if not entry.get(field)
            ]

            if missing:
                raise ValueError(
                    "Documento retornado sem campos obrigatórios: "
                    + ", ".join(missing)
                )

            normalized_entries.append(entry)

        return {
            "results": normalized_entries,
            "pagination": pagination,
        }

    def get_month_entries(self, year: int, month: int) -> list[dict]:
        all_entries = []
        page = 1
        visited_pages = set()

        while True:
            if page in visited_pages:
                raise RuntimeError(
                    f"Paginação repetida em {year}-{month:02d}, página {page}."
                )
            visited_pages.add(page)
            response_data = self.search_diaries(year=year, month=month, page=page,)
            parsed = self.parse_search_response(response_data)
            all_entries.extend(parsed["results"])
            pagination = parsed["pagination"]
            has_more = pagination.get("hasMoreItems", False)

            if not isinstance(has_more, bool):
                raise ValueError("Indicador hasMoreItems possui formato inválido.")
            if not has_more:
                break
            page += 1
        return all_entries

    @staticmethod
    def normalize_publication_date(value: str) -> str:
        if not value:
            raise ValueError("Data de publicação ausente.")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.date().isoformat()
        except ValueError as error:
            raise ValueError(f"Data de publicação inválida: {value}") from error

    
    @staticmethod
    def identify_edition_type(filename: str, full_text: str) -> str:
        def normalize(text: str) -> str:
            text = text.lower()
            replacements = {
                "á": "a", "à": "a", "ã": "a", "â": "a",
                "é": "e", "ê": "e", "í": "i",
                "ó": "o", "ô": "o", "õ": "o",
                "ú": "u", "ç": "c",
            }
            for original, replacement in replacements.items():
                text = text.replace(original, replacement)
            return text

        normalized_filename = normalize(filename)

        # Considera somente o cabeçalho, antes do início do conteúdo administrativo.
        normalized_text = normalize(full_text)
        header = re.split(
            r"\bpoder executivo\b|\bpoder legislativo\b",
            normalized_text,
            maxsplit=1,
        )[0]

        # Separa a classificação de referências a edições antigas no corpo do PDF.
        content = f"{normalized_filename} {header}"

        if re.search(r"\bsuplemento\b", content):
            return "suplemento"

        if re.search(
            r"\b(extraordinaria|edicao extra|edicao extraordinaria)\b",
            content,
        ):
            return "extraordinária"

        if re.search(r"\b(edicao ordinaria|edicao normal)\b", content):
            return "normal"

        return "não identificado"


    @staticmethod
    def _safe_filename(filename: str) -> str:
        filename = Path(filename).name
        filename = re.sub(r"[^a-zA-Z0-9._-]", "_", filename)
        return filename or "documento.pdf"

    def download_document(self, entry: dict) -> tuple[bytes, str]:
        document_id = entry["id"]
        filename = entry["name"]
        query = urlencode({"name": filename})
        download_url = (f"{self.DOWNLOAD_URL}/{document_id}/content?{query}")

        response = self.http.get(
            download_url,
            headers={
                "Accept": "application/pdf",
                "Referer": self.BASE_URL + "/",
            },
        )

        content = response.content
        content_type = response.headers.get("Content-Type", "").lower()

        if "application/pdf" not in content_type:
            raise ValueError(f"Resposta não é PDF. Content-Type: {content_type}")
        if not content.lstrip().startswith(b"%PDF-"):
            raise ValueError("Arquivo recebido não possui assinatura PDF.")
        return content, download_url

    def save_pdf(self, filename: str, content: bytes) -> Path:
        content_hash = hashlib.sha256(content).hexdigest()
        safe_name = self._safe_filename(filename)
        destination = self.download_dir / (f"{content_hash[:12]}_{safe_name}")
        destination.write_bytes(content)
        return destination

    def process_document(self, entry: dict) -> dict:
        publication_date = self.normalize_publication_date(entry["dataPublicacao"])
        content, download_url = self.download_document(entry)
        content_hash = hashlib.sha256(content).hexdigest()
        pdf_path = self.save_pdf(entry["name"], content)
        full_text = extract_pdf_text(content)

        edition_type = self.identify_edition_type(entry["name"],full_text,)
        collected_at = datetime.now().astimezone().isoformat(timespec="seconds")

        inserted = self.database.insert_edition(
            source=self.SOURCE_NAME,
            publication_date=publication_date,
            edition_number=str(entry["nrDiarioOficial"]),
            edition_type=edition_type,
            original_url=download_url,
            full_text=full_text,
            collected_at=collected_at,
            content_hash=content_hash,
        )

        return {
            "edition_number": str(entry["nrDiarioOficial"]),
            "publication_date": publication_date,
            "edition_type": edition_type,
            "original_url": download_url,
            "content_hash": content_hash,
            "text_length": len(full_text),
            "pdf_path": str(pdf_path),
            "inserted": inserted,
        }

    def collect(self, start_date: str, end_date: str) -> dict:
        self._validate_dates(start_date, end_date)
        entries_by_key = {}
        months = self._get_months(start_date, end_date)

        for year, month in months:
            monthly_entries = self.get_month_entries(year, month)

            for entry in monthly_entries:
                publication_date = self.normalize_publication_date(entry["dataPublicacao"])

                if start_date <= publication_date <= end_date:
                    key = (entry["id"], entry["name"])
                    entries_by_key[key] = entry
        entries = list(entries_by_key.values())

        report = {
            "source": self.SOURCE_NAME,
            "start_date": start_date,
            "end_date": end_date,
            "found": len(entries),
            "processed": 0,
            "inserted": 0,
            "duplicates": 0,
            "failed": 0,
            "failures": [],
            "editions": [],
            "generated_at": datetime.now().astimezone().isoformat(
                timespec="seconds"
            ),
        }

        for entry in entries:
            try:
                result = self.process_document(entry)
                report["processed"] += 1

                if result["inserted"]:
                    report["inserted"] += 1
                else:
                    report["duplicates"] += 1
                report["editions"].append(result)

            except Exception as error:
                report["failed"] += 1

                report["failures"].append({
                    "document_id": entry.get("id"),
                    "filename": entry.get("name"),
                    "edition_number": entry.get("nrDiarioOficial"),
                    "error": str(error),
                })

        return report
