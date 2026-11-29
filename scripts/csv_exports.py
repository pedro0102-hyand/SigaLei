import argparse
import csv
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = PROJECT_ROOT / "data" / "diarios.db"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "exports"

COLUMNS = [
    "id",
    "source",
    "publication_date",
    "edition_number",
    "edition_type",
    "original_url",
    "full_text",
    "collected_at",
    "content_hash",
]

def parse_arguments():

    parser = argparse.ArgumentParser(description="Exporta os registros do banco SQLite para arquivos CSV.")
    parser.add_argument("--source", choices=["both", "macapa", "fortaleza"], default="both", help="Fonte que será exportada. Padrão: both.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Caminho do banco SQLite.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Diretório onde os arquivos CSV serão salvos.")
    return parser.parse_args()

def get_records(connection, source=None):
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
    """

    parameters = ()

    if source is not None:
        query += " WHERE source = ?"
        parameters = (source,)
    query += " ORDER BY publication_date, source, edition_number"
    connection.row_factory = sqlite3.Row
    return connection.execute(query, parameters).fetchall()

def export_csv(records, output_path):
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open(
        mode="w",
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=COLUMNS,
            delimiter=",",
            extrasaction="ignore",
        )

        writer.writeheader()
        for record in records:
            writer.writerow(dict(record))
    return len(records)

def main():
    args = parse_arguments()
    if not args.db.exists():
        raise FileNotFoundError(f"Banco de dados não encontrado: {args.db}")

    sources = (
        ["macapa", "fortaleza"]
        if args.source == "both"
        else [args.source]
    )

    with sqlite3.connect(args.db) as connection:
        if args.source == "both":
            all_records = get_records(connection)

            total = export_csv(
                all_records,
                args.output_dir / "diarios.csv",
            )

            print(
                f"CSV geral: {total} registros exportados."
            )

        for source in sources:
            
            records = get_records(connection, source)
            output_path = args.output_dir / f"{source}.csv"
            count = export_csv(records, output_path)

            print(
                f"{source.capitalize()}: {count} registros exportados."
            )
            print(f"Arquivo: {output_path}")

    print("\nEXPORTAÇÃO CONCLUÍDA.")

if __name__ == "__main__":
    main()
