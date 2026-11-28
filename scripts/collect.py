
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from src.collectors.macapa import MacapaCollector
from src.database.db import Database

TIMEZONE = ZoneInfo("America/Sao_Paulo")


def get_default_interval():
    end_date = datetime.now(TIMEZONE).date()
    start_date = end_date - timedelta(days=59)

    return start_date.isoformat(), end_date.isoformat()


def save_report(report: dict, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=4
        )


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Coletor dos Diários Oficiais de Macapá."
    )

    default_start, default_end = get_default_interval()

    parser.add_argument(
        "--start-date",
        default=default_start,
        help="Data inicial no formato YYYY-MM-DD."
    )

    parser.add_argument(
        "--end-date",
        default=default_end,
        help="Data final no formato YYYY-MM-DD."
    )

    parser.add_argument(
        "--db",
        default="data/diarios.db",
        help="Caminho do banco SQLite."
    )

    parser.add_argument(
        "--output",
        default="data/reports/macapa_latest.json",
        help="Caminho do relatório JSON."
    )

    parser.add_argument(
        "--from-db",
        action="store_true",
        help="Reconstrói o relatório usando os dados existentes no banco, sem acessar o portal."
    )

    return parser.parse_args()


def rebuild_report_from_database(
    db_path: str,
    start_date: str,
    end_date: str
) -> dict:
    """Reconstrói o relatório a partir das edições já armazenadas."""

    database = Database(db_path)

    try:
        all_editions = database.get_all_editions()

        editions = [
            edition
            for edition in all_editions
            if edition["source"] == "macapa"
            and start_date <= edition["publication_date"] <= end_date
        ]

        processed_editions = []

        for edition in editions:
            processed_editions.append({
                "edition_number": edition["edition_number"],
                "publication_date": edition["publication_date"],
                "original_url": edition["original_url"],
                "content_hash": edition["content_hash"],
                "text_length": len(edition["full_text"].strip()),
                "edition_type": edition["edition_type"],
                "inserted": True
            })

        return {
            "source": "macapa",
            "start_date": start_date,
            "end_date": end_date,
            "found": len(editions),
            "processed": len(editions),
            "inserted": len(editions),
            "duplicates": 0,
            "failed": 0,
            "failures": [],
            "editions": processed_editions,
            "generated_at": datetime.now(TIMEZONE).isoformat(
                timespec="seconds"
            ),
            "database": db_path,
            "report_type": "reconstructed_from_database"
        }

    finally:
        del database


def main() -> int:
    args = parse_arguments()

    try:
        start_date = datetime.strptime(
            args.start_date,
            "%Y-%m-%d"
        ).date()

        end_date = datetime.strptime(
            args.end_date,
            "%Y-%m-%d"
        ).date()

        if start_date > end_date:
            raise ValueError(
                "A data inicial não pode ser posterior à data final."
            )

    except ValueError as error:
        print(f"Erro no intervalo informado: {error}")
        return 1

    print("=" * 60)
    print("RELATÓRIO DO DIÁRIO OFICIAL DE MACAPÁ")
    print("=" * 60)

    print(f"Data inicial: {args.start_date}")
    print(f"Data final:   {args.end_date}")
    print(f"Banco:        {args.db}")
    print()

    collector = None

    try:

        if args.from_db:
            print("Modo: reconstrução a partir do banco de dados.")
            print("Nenhuma requisição será feita ao portal.")
            print()

            report = rebuild_report_from_database(
                db_path=args.db,
                start_date=args.start_date,
                end_date=args.end_date
            )

        else:
            print("Modo: coleta no portal.")
            print()

            collector = MacapaCollector(database=None)
            collector.database = Database(args.db)

            report = collector.collect(
                start_date=args.start_date,
                end_date=args.end_date
            )

            report["generated_at"] = datetime.now(
                TIMEZONE
            ).isoformat(timespec="seconds")

            report["database"] = args.db

        output_path = Path(args.output)

        save_report(
            report=report,
            output_path=output_path
        )

        print("RESULTADO")
        print("-" * 60)
        print(f"Edições encontradas:  {report['found']}")
        print(f"Edições processadas:  {report['processed']}")
        print(f"Edições inseridas:    {report['inserted']}")
        print(f"Duplicatas:           {report['duplicates']}")
        print(f"Falhas:               {report['failed']}")
        print()
        print(f"Relatório salvo em: {output_path}")

        if report["failures"]:
            print()
            print("FALHAS ENCONTRADAS:")

            for failure in report["failures"]:
                print(
                    f"- Edição {failure.get('edition_id')}: "
                    f"{failure.get('error')}"
                )

        if report["failed"] > 0:
            print("\nA operação terminou com falhas.")
            return 1

        if report["processed"] != report["found"]:
            print(
                "\nA quantidade processada não corresponde "
                "à quantidade encontrada."
            )
            return 1

        print("\nOperação finalizada sem falhas.")
        return 0

    except Exception as error:
        print(f"Erro durante a operação: {error}")
        return 1

    finally:
        if collector is not None:
            collector.close()


if __name__ == "__main__":
    sys.exit(main())

