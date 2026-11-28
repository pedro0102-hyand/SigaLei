
import argparse
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse


VALID_SOURCES = ("macapa", "fortaleza")


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Verifica a integridade dos dados coletados."
    )

    parser.add_argument(
        "--db",
        default="data/diarios.db",
        help="Caminho do banco SQLite."
    )

    parser.add_argument(
        "--report",
        help="Relatório JSON. Por padrão, utiliza o relatório da fonte."
    )

    parser.add_argument(
        "--source",
        choices=VALID_SOURCES,
        default="macapa",
        help="Fonte que será verificada."
    )

    parser.add_argument(
        "--start-date",
        help="Data inicial no formato YYYY-MM-DD."
    )

    parser.add_argument(
        "--end-date",
        help="Data final no formato YYYY-MM-DD."
    )

    parser.add_argument(
        "--min-text-length",
        type=int,
        default=100,
        help="Quantidade mínima de caracteres para considerar o texto válido."
    )

    parser.add_argument(
        "--pdf-dir",
        help="Diretório dos PDFs. Por padrão, utiliza data/pdfs/<fonte>."
    )

    return parser.parse_args()


def get_report_path(report_argument: str | None, source: str) -> Path:
    if report_argument:
        return Path(report_argument)

    return Path(f"data/reports/{source}_latest.json")


def load_report(report_path: Path) -> dict:
    if not report_path.exists():
        raise FileNotFoundError(
            f"Relatório não encontrado: {report_path}"
        )

    with report_path.open("r", encoding="utf-8") as file:
        report = json.load(file)

    if not isinstance(report, dict):
        raise ValueError("O conteúdo do relatório deve ser um objeto JSON.")

    return report


def load_editions(
    database_path: Path,
    source: str,
    start_date: str = None,
    end_date: str = None
) -> list[dict]:

    if not database_path.exists():
        raise FileNotFoundError(
            f"Banco de dados não encontrado: {database_path}"
        )

    query = """
        SELECT
            id,
            source,
            publication_date,
            edition_number,
            edition_type,
            original_url,
            full_text,
            collected_at,
            content_hash
        FROM editions
        WHERE source = ?
    """

    parameters = [source]

    if start_date:
        query += " AND publication_date >= ?"
        parameters.append(start_date)

    if end_date:
        query += " AND publication_date <= ?"
        parameters.append(end_date)

    query += " ORDER BY publication_date, edition_number"

    with sqlite3.connect(database_path) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            query,
            parameters
        ).fetchall()

        return [dict(row) for row in rows]


def verify_date(value: str, field_name: str) -> None:
    if value is None:
        return

    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError as error:
        raise ValueError(
            f"{field_name} deve estar no formato YYYY-MM-DD."
        ) from error


def verify_collected_at(value: str) -> bool:
    """Verifica se a data de coleta é ISO 8601 com fuso horário."""

    try:
        collected_at = datetime.fromisoformat(value)
        return (
            collected_at.tzinfo is not None
            and collected_at.utcoffset() is not None
        )
    except (ValueError, TypeError):
        return False


def verify_editions(
    editions: list[dict],
    report: dict,
    source: str,
    start_date: str = None,
    end_date: str = None,
    min_text_length: int = 100,
    pdf_dir: Path = None
) -> dict:
    """Verifica integridade e consistência dos documentos."""

    errors = []
    warnings = []

    if not editions:
        errors.append(
            "Nenhuma edição foi encontrada no banco de dados."
        )

    urls = []
    hashes = []

    empty_text = 0
    suspicious_text = 0
    missing_fields = 0
    invalid_dates = 0
    invalid_timestamps = 0
    invalid_urls = 0
    missing_pdfs = 0

    database_by_url = {
        edition["original_url"]: edition
        for edition in editions
    }

    for edition in editions:
        edition_id = edition["id"]

        required_fields = [
            "source",
            "publication_date",
            "edition_number",
            "edition_type",
            "original_url",
            "full_text",
            "collected_at",
            "content_hash"
        ]

        for field in required_fields:
            value = edition[field]

            if value is None or (
                isinstance(value, str) and not value.strip()
            ):
                missing_fields += 1

                errors.append(
                    f"Edição {edition_id}: campo obrigatório "
                    f"ausente ({field})."
                )

        publication_date = edition["publication_date"]

        try:
            datetime.strptime(publication_date, "%Y-%m-%d")
        except (ValueError, TypeError):
            invalid_dates += 1
            errors.append(
                f"Edição {edition_id}: data de publicação inválida."
            )

        if not verify_collected_at(edition["collected_at"]):
            invalid_timestamps += 1
            errors.append(
                f"Edição {edition_id}: collected_at inválido "
                "ou sem fuso horário."
            )

        original_url = edition["original_url"]
        parsed_url = urlparse(original_url or "")

        if (
            parsed_url.scheme not in ("http", "https")
            or not parsed_url.netloc
        ):
            invalid_urls += 1
            errors.append(
                f"Edição {edition_id}: URL original inválida."
            )

        urls.append(original_url)
        hashes.append(edition["content_hash"])

        text = edition["full_text"] or ""
        normalized_text = text.strip()

        if not normalized_text:
            empty_text += 1
            errors.append(
                f"Edição {edition_id}: texto extraído vazio."
            )

        elif len(normalized_text) < min_text_length:
            suspicious_text += 1
            warnings.append(
                f"Edição {edition_id}: texto muito curto "
                f"({len(normalized_text)} caracteres)."
            )

        if pdf_dir is not None:
            content_hash = edition["content_hash"] or ""

            pdf_matches = list(
                pdf_dir.glob(f"{content_hash[:12]}_*.pdf")
            )

            if not pdf_matches:
                missing_pdfs += 1
                errors.append(
                    f"Edição {edition_id}: PDF original não encontrado."
                )

    duplicate_urls = [
        value
        for value, count in Counter(urls).items()
        if value and count > 1
    ]

    duplicate_hashes = [
        value
        for value, count in Counter(hashes).items()
        if value and count > 1
    ]

    if duplicate_urls:
        errors.append(
            f"Foram encontradas {len(duplicate_urls)} URLs duplicadas."
        )

    if duplicate_hashes:
        warnings.append(
            f"Foram encontrados {len(duplicate_hashes)} hashes "
            "de conteúdo repetidos. Verifique se são documentos "
            "legitimamente iguais."
        )

    if report.get("source") != source:
        errors.append(
            "A fonte informada não corresponde à fonte do relatório."
        )

    report_start = report.get("start_date")
    report_end = report.get("end_date")

    if start_date and report_start != start_date:
        errors.append(
            "A data inicial do relatório não corresponde "
            "à data solicitada."
        )

    if end_date and report_end != end_date:
        errors.append(
            "A data final do relatório não corresponde "
            "à data solicitada."
        )

    found = report.get("found")
    processed = report.get("processed")
    failed = report.get("failed", 0)

    if (
        not isinstance(found, int)
        or not isinstance(processed, int)
        or not isinstance(failed, int)
    ):
        errors.append(
            "Os campos found, processed e failed devem ser números inteiros."
        )
    else:
        if found != processed:
            errors.append(
                f"Quantidade inconsistente: {found} encontradas "
                f"e {processed} processadas."
            )

        if found != len(editions):
            errors.append(
                f"Relatório informa {found} edições, "
                f"mas o banco contém {len(editions)}."
            )

        if failed > 0:
            errors.append(
                f"O relatório registra {failed} falha(s)."
            )

    if report.get("failures"):
        warnings.append(
            f"O relatório contém {len(report['failures'])} "
            "registro(s) de falha."
        )

    report_editions = report.get("editions")

    if not isinstance(report_editions, list):
        errors.append(
            "O relatório não contém uma lista válida de edições."
        )

    else:
        report_urls = []
        inconsistent_records = 0

        fields_to_compare = [
            "edition_number",
            "publication_date",
            "edition_type",
            "content_hash",
        ]

        for item in report_editions:
            if not isinstance(item, dict):
                inconsistent_records += 1
                continue

            report_url = item.get("original_url")
            report_urls.append(report_url)

            database_edition = database_by_url.get(report_url)

            if database_edition is None:
                inconsistent_records += 1
                continue

            database_text_length = len(
                (database_edition["full_text"] or "").strip()
            )

            if item.get("text_length") != database_text_length:
                inconsistent_records += 1

            for field in fields_to_compare:
                if item.get(field) != database_edition[field]:
                    inconsistent_records += 1

        duplicate_report_urls = [
            url
            for url, count in Counter(report_urls).items()
            if url and count > 1
        ]

        if duplicate_report_urls:
            errors.append(
                "A lista de edições do relatório contém URLs duplicadas."
            )

        if inconsistent_records:
            errors.append(
                f"{inconsistent_records} registro(s) do relatório "
                "não correspondem aos dados do banco."
            )

        if set(report_urls) != set(database_by_url.keys()):
            errors.append(
                "A lista de edições do relatório não corresponde "
                "à lista de edições do banco."
            )

    return {
        "valid": len(errors) == 0,
        "total_editions": len(editions),
        "empty_text": empty_text,
        "suspicious_text": suspicious_text,
        "missing_fields": missing_fields,
        "invalid_dates": invalid_dates,
        "invalid_timestamps": invalid_timestamps,
        "invalid_urls": invalid_urls,
        "duplicate_urls": len(duplicate_urls),
        "duplicate_hashes": len(duplicate_hashes),
        "missing_pdfs": missing_pdfs,
        "errors": errors,
        "warnings": warnings
    }


def main() -> int:
    args = parse_arguments()

    try:
        verify_date(args.start_date, "Data inicial")
        verify_date(args.end_date, "Data final")

        if (
            args.start_date
            and args.end_date
            and args.start_date > args.end_date
        ):
            raise ValueError(
                "A data inicial não pode ser posterior à data final."
            )

        if args.min_text_length < 1:
            raise ValueError(
                "O tamanho mínimo do texto deve ser maior que zero."
            )

        report_path = get_report_path(
            args.report,
            args.source
        )

        report = load_report(report_path)

        editions = load_editions(
            database_path=Path(args.db),
            source=args.source,
            start_date=args.start_date,
            end_date=args.end_date
        )

        pdf_directory = Path(
            args.pdf_dir or f"data/pdfs/{args.source}"
        )

        if not pdf_directory.exists():
            pdf_directory = None

        result = verify_editions(
            editions=editions,
            report=report,
            source=args.source,
            start_date=args.start_date,
            end_date=args.end_date,
            min_text_length=args.min_text_length,
            pdf_dir=pdf_directory
        )

        print("=" * 60)
        print("VERIFICAÇÃO DOS DADOS")
        print("=" * 60)

        print(f"Fonte:                {args.source}")
        print(f"Relatório:            {report_path}")
        print(f"Edições no banco:     {result['total_editions']}")
        print(f"Textos vazios:        {result['empty_text']}")
        print(f"Textos suspeitos:     {result['suspicious_text']}")
        print(f"Campos ausentes:      {result['missing_fields']}")
        print(f"Datas inválidas:      {result['invalid_dates']}")
        print(f"Coletas inválidas:    {result['invalid_timestamps']}")
        print(f"URLs inválidas:       {result['invalid_urls']}")
        print(f"URLs duplicadas:      {result['duplicate_urls']}")
        print(f"Hashes repetidos:     {result['duplicate_hashes']}")

        if pdf_directory is not None:
            print(f"PDFs não encontrados: {result['missing_pdfs']}")
        else:
            print(
                "Verificação de PDFs:  não realizada "
                "(diretório ausente)"
            )

        if result["warnings"]:
            print("\nAVISOS:")

            for warning in result["warnings"]:
                print(f"- {warning}")

        if result["errors"]:
            print("\nERROS:")

            for error in result["errors"]:
                print(f"- {error}")

        print()

        if not result["valid"]:
            print("VERIFICAÇÃO REPROVADA.")
            return 1

        print("VERIFICAÇÃO APROVADA.")
        return 0

    except Exception as error:
        print(f"Erro durante a verificação: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())



