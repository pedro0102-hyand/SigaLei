
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from src.collectors.macapa import MacapaCollector
from src.collectors.fortaleza import FortalezaCollector
from src.database.db import Database

TIMEZONE = ZoneInfo("America/Sao_Paulo")

COLLECTORS = {
    "macapa": MacapaCollector,
    "fortaleza": FortalezaCollector,
}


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
        description="Coletor dos Diários Oficiais de Macapá e Fortaleza."
    )

    default_start, default_end = get_default_interval()

    parser.add_argument(
        "--source",
        choices=["macapa", "fortaleza", "both"],
        default="macapa",
        help="Fonte a coletar: macapa, fortaleza ou both. Padrão: macapa."
    )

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
        default=None,
        help="Caminho do relatório JSON. Se omitido, usa um arquivo por fonte."
    )

    parser.add_argument(
        "--from-db",
        action="store_true",
        help="Reconstrói os relatórios usando o banco, sem acessar os portais."
    )

    return parser.parse_args()


def rebuild_report_from_database(
    db_path: str,
    start_date: str,
    end_date: str,
    source: str
) -> dict:
    """Reconstrói o relatório usando as edições já armazenadas."""

    database = Database(db_path)

    try:
        all_editions = database.get_all_editions()

        editions = [
            edition
            for edition in all_editions
            if edition["source"] == source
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
            "source": source,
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


def get_sources(source_argument: str) -> list[str]:
    if source_argument == "both":
        return ["macapa", "fortaleza"]

    return [source_argument]


def get_output_path(
    source: str,
    output_argument: str | None,
    multiple_sources: bool
) -> Path:
    if output_argument is None:
        return Path(f"data/reports/{source}_latest.json")

    output_path = Path(output_argument)

    if multiple_sources:
        return output_path.with_name(
            f"{output_path.stem}_{source}{output_path.suffix or '.json'}"
        )

    return output_path


def close_collector(collector) -> None:
    if collector is None:
        return

    if hasattr(collector, "close"):
        collector.close()
    elif hasattr(collector, "http"):
        collector.http.close()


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

    sources = get_sources(args.source)
    multiple_sources = len(sources) > 1

    print("=" * 60)
    print("COLETORES DOS DIÁRIOS OFICIAIS")
    print("=" * 60)
    print(f"Fontes:       {', '.join(sources)}")
    print(f"Data inicial: {args.start_date}")
    print(f"Data final:   {args.end_date}")
    print(f"Banco:        {args.db}")
    print(f"Modo:         {'Banco de dados' if args.from_db else 'Coleta online'}")
    print()

    exit_code = 0

    for source in sources:
        print("=" * 60)
        print(f"FONTE: {source.upper()}")
        print("=" * 60)

        collector = None

        try:
            if args.from_db:
                print("Reconstruindo relatório a partir do banco.")
                report = rebuild_report_from_database(
                    db_path=args.db,
                    start_date=args.start_date,
                    end_date=args.end_date,
                    source=source
                )

            else:
                print("Iniciando coleta no portal.")

                database = Database(args.db)
                collector_class = COLLECTORS[source]

                collector = collector_class(database=database)

                report = collector.collect(
                    start_date=args.start_date,
                    end_date=args.end_date
                )

                report["generated_at"] = datetime.now(
                    TIMEZONE
                ).isoformat(timespec="seconds")

                report["database"] = args.db

            output_path = get_output_path(
                source=source,
                output_argument=args.output,
                multiple_sources=multiple_sources
            )

            save_report(report, output_path)

            print()
            print("RESULTADO")
            print("-" * 60)
            print(f"Edições encontradas:  {report['found']}")
            print(f"Edições processadas:  {report['processed']}")
            print(f"Edições inseridas:    {report['inserted']}")
            print(f"Duplicatas:           {report['duplicates']}")
            print(f"Falhas:               {report['failed']}")
            print(f"Relatório:            {output_path}")

            if report["failures"]:
                print()
                print("FALHAS ENCONTRADAS:")

                for failure in report["failures"]:
                    print(
                        f"- Documento {failure.get('document_id', failure.get('edition_id', 'desconhecido'))}: "
                        f"{failure.get('error')}"
                    )

            if report["failed"] > 0:
                print("\nA operação terminou com falhas.")
                exit_code = 1

            elif report["processed"] != report["found"]:
                print(
                    "\nA quantidade processada não corresponde "
                    "à quantidade encontrada."
                )
                exit_code = 1

            else:
                print("\nOperação finalizada sem falhas.")

        except Exception as error:
            print(f"Erro durante a operação de {source}: {error}")
            exit_code = 1

        finally:
            close_collector(collector)

        print()

    return exit_code


if __name__ == "__main__":
    sys.exit(main())

