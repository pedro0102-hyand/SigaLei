
import argparse
import sqlite3
from pathlib import Path

from src.extractors.pdf_extractor import extract_pdf_text


MIN_TEXT_LENGTH = 1000


def find_pdf(pdf_dir: Path, content_hash: str) -> Path | None:
    """Localiza o PDF pelo prefixo do hash armazenado no banco."""

    matches = list(pdf_dir.glob(f"{content_hash[:12]}_*.pdf"))

    if not matches:
        return None

    return matches[0]


def reprocess_ocr(
    db_path: str,
    pdf_dir: str,
    source: str
) -> None:
    """Reprocessa PDFs com texto ausente ou insuficiente usando OCR."""

    database_path = Path(db_path)
    pdf_directory = Path(pdf_dir)

    if not database_path.exists():
        raise FileNotFoundError(
            f"Banco de dados não encontrado: {database_path}"
        )

    if not pdf_directory.exists():
        raise FileNotFoundError(
            f"Diretório de PDFs não encontrado: {pdf_directory}"
        )

    with sqlite3.connect(database_path) as connection:

        connection.row_factory = sqlite3.Row

        editions = connection.execute(
            """
            SELECT id, edition_number, original_url, content_hash
            FROM editions
            WHERE source = ?
              AND (
                  full_text IS NULL
                  OR LENGTH(TRIM(full_text)) < ?
              )
            ORDER BY publication_date
            """,
            (source, MIN_TEXT_LENGTH)
        ).fetchall()

        total = len(editions)

        print(f"\nFonte: {source}")
        print(f"Edições que precisam de OCR: {total}")
        print(f"Limite mínimo de texto: {MIN_TEXT_LENGTH} caracteres")
        print("=" * 60)

        updated = 0
        failed = 0
        skipped = 0

        for index, edition in enumerate(editions, start=1):

            edition_number = edition["edition_number"]
            content_hash = edition["content_hash"]

            print(
                f"\n[{index}/{total}] "
                f"Processando edição {edition_number}..."
            )

            pdf_path = find_pdf(pdf_directory, content_hash)

            if pdf_path is None:
                print("ERRO: PDF não encontrado.")
                failed += 1
                continue

            try:
                pdf_content = pdf_path.read_bytes()

                extracted_text = extract_pdf_text(pdf_content).strip()

                if not extracted_text:
                    print("ERRO: OCR não conseguiu extrair texto.")
                    failed += 1
                    continue

                if len(extracted_text) < MIN_TEXT_LENGTH:
                    print(
                        "AVISO: Texto extraído continua abaixo do limite "
                        f"({len(extracted_text)} caracteres)."
                    )
                    skipped += 1
                    continue

                connection.execute(
                    """
                    UPDATE editions
                    SET full_text = ?
                    WHERE id = ?
                    """,
                    (extracted_text, edition["id"])
                )

                connection.commit()

                updated += 1

                print(
                    f"OK: {len(extracted_text):,} caracteres extraídos."
                )

            except Exception as error:
                print(f"ERRO: {error}")
                failed += 1

        print("\n" + "=" * 60)
        print("RESULTADO DO REPROCESSAMENTO")
        print("=" * 60)
        print(f"Encontradas: {total}")
        print(f"Atualizadas: {updated}")
        print(f"Não recuperadas: {skipped}")
        print(f"Falhas: {failed}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Reprocessa PDFs com OCR e atualiza o banco."
    )

    parser.add_argument(
        "--db",
        default="data/diarios.db"
    )

    parser.add_argument(
        "--pdf-dir",
        default="data/pdfs/macapa"
    )

    parser.add_argument(
        "--source",
        default="macapa"
    )

    args = parser.parse_args()

    reprocess_ocr(
        db_path=args.db,
        pdf_dir=args.pdf_dir,
        source=args.source
    )

