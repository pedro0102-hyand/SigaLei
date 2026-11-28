import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from src.collectors.macapa import MacapaCollector

TIMEZONE = ZoneInfo("America/Sao_Paulo")

def get_default_interval():
   
    end_date = datetime.now(TIMEZONE).date()
    start_date = end_date - timedelta(days=59)
    return (start_date.isoformat(),end_date.isoformat())

def save_report(report: dict, output_path: Path) -> None:
  
    output_path.parent.mkdir(parents=True, exist_ok=True,)
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False,indent=4)

def parse_arguments():
    parser = argparse.ArgumentParser(description="Coletor dos Diários Oficiais de Macapá.")
    default_start, default_end = get_default_interval()

    parser.add_argument(
        "--start-date",
        default=default_start,
        help="Data inicial no formato YYYY-MM-DD.",
    )

    parser.add_argument(
        "--end-date",
        default=default_end,
        help="Data final no formato YYYY-MM-DD.",
    )

    parser.add_argument(
        "--db",
        default="data/diarios.db",
        help="Caminho do banco SQLite.",
    )

    parser.add_argument(
        "--output",
        default="data/reports/macapa_latest.json",
        help="Caminho do relatório JSON.",
    )

    return parser.parse_args()


def main() -> int:
    args = parse_arguments()

    try:
        start_date = datetime.strptime(
            args.start_date,
            "%Y-%m-%d",
        ).date()

        end_date = datetime.strptime(
            args.end_date,
            "%Y-%m-%d",
        ).date()

        if start_date > end_date:
            raise ValueError(
                "A data inicial não pode ser posterior à data final."
            )

    except ValueError as error:
        print(f"Erro no intervalo informado: {error}")
        return 1

    print("=" * 60)
    print("COLETA DO DIÁRIO OFICIAL DE MACAPÁ")
    print("=" * 60)
    print(f"Data inicial: {args.start_date}")
    print(f"Data final:   {args.end_date}")
    print(f"Banco:        {args.db}")
    print()
    collector = None

    try:
        collector = MacapaCollector(
            database=None,
        )

        # Utiliza o banco informado pelo usuário.
        from src.database.db import Database
        collector.database = Database(args.db)
        report = collector.collect(start_date=args.start_date, end_date=args.end_date,)
        report["generated_at"] = datetime.now(TIMEZONE).isoformat(timespec="seconds")
        report["database"] = args.db
        output_path = Path(args.output)
        save_report(report=report, output_path=output_path,)
        print("RESULTADO DA COLETA")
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
            print()
            print("A coleta terminou com falhas.")
            return 1

        if report["processed"] != report["found"]:
            print()
            print(
                "A quantidade processada não corresponde "
                "à quantidade encontrada."
            )
            return 1

        print()
        print("Coleta finalizada sem falhas.")
        return 0

    except Exception as error:
        print(f"Erro durante a coleta: {error}")
        return 1

    finally:
        if collector is not None:
            collector.close()

if __name__ == "__main__":
    sys.exit(main())
