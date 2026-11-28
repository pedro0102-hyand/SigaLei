import argparse
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Verifica a integridade dos dados coletados."
    )

    parser.add_argument(
        "--db",
        default="data/diarios.db",
        help="Caminho do banco SQLite.",
    )

    parser.add_argument(
        "--report",
        default="data/reports/macapa_latest.json",
        help="Relatório JSON da coleta.",
    )

    parser.add_argument(
        "--source",
        default="macapa",
        help="Fonte que será verificada.",
    )

    parser.add_argument(
        "--start-date",
        required=False,
        help="Data inicial no formato YYYY-MM-DD.",
    )

    parser.add_argument(
        "--end-date",
        required=False,
        help="Data final no formato YYYY-MM-DD.",
    )

    parser.add_argument(
        "--min-text-length",
        type=int,
        default=100,
        help="Quantidade mínima de caracteres para considerar o texto válido.",
    )

    return parser.parse_args()


def load_report(report_path: Path) -> dict:
    if not report_path.exists():
        raise FileNotFoundError(
            f"Relatório não encontrado: {report_path}"
        )

    with report_path.open(
        "r",
        encoding="utf-8",
    ) as file:
        return json.load(file)


def load_editions(
    database_path: Path,
    source: str,
    start_date: str = None,
    end_date: str = None,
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
            parameters,
        ).fetchall()

        return [
            dict(row)
            for row in rows
        ]


def verify_date(value: str, field_name: str) -> None:
    if value is None:
        return

    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError as error:
        raise ValueError(
            f"{field_name} deve estar no formato YYYY-MM-DD."
        ) from error


def verify_editions(
    editions: list[dict],
    report: dict,
    min_text_length: int = 100,
) -> dict:
    """
    Verifica integridade e consistência dos documentos.

    Critérios:
    - Existência de documentos;
    - Campos obrigatórios;
    - Texto extraído;
    - Texto potencialmente ilegível;
    - Duplicatas por URL e hash;
    - Falhas registradas na coleta;
    - Correspondência entre encontrados e processados.
    """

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
            "content_hash",
        ]

        for field in required_fields:
            if edition[field] is None or edition[field] == "":
                missing_fields += 1

                errors.append(
                    f"Edição {edition_id}: campo obrigatório "
                    f"ausente ({field})."
                )

        urls.append(edition["original_url"])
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
            "de conteúdo repetidos. Verifique se são versões "
            "duplicadas ou documentos legitimamente iguais."
        )

    found = report.get("found")
    processed = report.get("processed")
    failed = report.get("failed", 0)

    if found is None or processed is None:
        errors.append(
            "O relatório não contém os campos found e processed."
        )
    else:
        if found != processed:
            errors.append(
                f"Quantidade inconsistente: {found} edições encontradas "
                f"e {processed} processadas."
            )

    if failed:
        errors.append(
            f"A coleta registrou {failed} falha(s)."
        )

    if report.get("failures"):
        warnings.append(
            f"O relatório contém {len(report['failures'])} "
            "registro(s) de falha."
        )

    if report.get("source") != "macapa":
        warnings.append(
            "O relatório não identifica Macapá como fonte."
        )

    return {
        "valid": len(errors) == 0,
        "total_editions": len(editions),
        "empty_text": empty_text,
        "suspicious_text": suspicious_text,
        "missing_fields": missing_fields,
        "duplicate_urls": len(duplicate_urls),
        "duplicate_hashes": len(duplicate_hashes),
        "errors": errors,
        "warnings": warnings,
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

        report = load_report(
            Path(args.report)
        )

        editions = load_editions(
            database_path=Path(args.db),
            source=args.source,
            start_date=args.start_date,
            end_date=args.end_date,
        )

        result = verify_editions(
            editions=editions,
            report=report,
            min_text_length=args.min_text_length,
        )

        print("=" * 60)
        print("VERIFICAÇÃO DOS DADOS")
        print("=" * 60)

        print(f"Fonte:                {args.source}")
        print(f"Edições no banco:     {result['total_editions']}")
        print(f"Textos vazios:        {result['empty_text']}")
        print(f"Textos suspeitos:     {result['suspicious_text']}")
        print(f"Campos ausentes:      {result['missing_fields']}")
        print(f"URLs duplicadas:      {result['duplicate_urls']}")
        print(f"Hashes repetidos:     {result['duplicate_hashes']}")

        if result["warnings"]:
            print()
            print("AVISOS:")

            for warning in result["warnings"]:
                print(f"- {warning}")

        if result["errors"]:
            print()
            print("ERROS:")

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

