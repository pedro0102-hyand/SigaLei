import hashlib
import re
from datetime import datetime
from zoneinfo import ZoneInfo

BRASILIA_TIMEZONE = ZoneInfo("America/Sao_Paulo")

def normalize_date(date_string: str) -> str:

    if not isinstance(date_string, str) or not date_string.strip():
        raise ValueError("A data informada está vazia ou é inválida.")
    formats = ("%d/%m/%Y","%d.%m.%Y","%Y-%m-%d")
    for date_format in formats:
        try:
            parsed_date = datetime.strptime(date_string.strip(),date_format,)
            return parsed_date.strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Formato de data não reconhecido: {date_string}")

def calculate_sha256(content: bytes) -> str:

    if not isinstance(content, bytes):
        raise TypeError("O conteúdo precisa ser do tipo bytes.")
    return hashlib.sha256(content).hexdigest()

def get_collection_timestamp() -> str:
    return datetime.now(BRASILIA_TIMEZONE).isoformat(timespec="seconds")

def normalize_edition_number(
    title: str,
    edition_id: str,
) -> str:

    if title:
        patterns = (
            r"N[º°o]\s*:?\s*(\d+)",
            r"NÚMERO\s*:?\s*(\d+)",
            r"NUMERO\s*:?\s*(\d+)",
        )

        for pattern in patterns:
            match = re.search(pattern, title, flags=re.IGNORECASE,)
            if match:
                return match.group(1)

    if edition_id is None or not str(edition_id).strip():
        raise ValueError("Não foi possível identificar o número da edição.")
    return str(edition_id).strip()

def identify_edition_type(text: str) -> str:

    if not isinstance(text, str) or not text.strip():
        return "não identificado"
    normalized_text = text[:10000].upper()

    normalized_text = (
        normalized_text
        .replace("EDIÇÃO", "EDICAO")
        .replace("EXTRAORDINÁRIO", "EXTRAORDINARIO")
    )

    if re.search(r"\bSUPLEMENTO\b", normalized_text):
        return "suplemento"

    if re.search(
        r"\bEDI[CÇ][AÃ]O\s+EXTRAORDIN[AÁ]RIA\b",
        normalized_text,
    ):
        return "extraordinário"

    if re.search(
        r"\bEDI[CÇ][AÃ]O\s+EXTRA\b",
        normalized_text,
    ):
        return "extraordinário"

    if re.search(
        r"\bEXTRAORDIN[AÁ]RIO\b",
        normalized_text,
    ):
        return "extraordinário"

    if (
        "DIARIO OFICIAL" in normalized_text
        or "DIÁRIO OFICIAL" in normalized_text
    ):
        return "normal"
    return "não identificado"
