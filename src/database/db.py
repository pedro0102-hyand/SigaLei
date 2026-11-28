import sqlite3
from pathlib import Path

class Database:
   
    def __init__(self, db_path: str = "data/diarios.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents = True, exist_ok = True)
        self.initialize()

    def initialize(self) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS editions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    publication_date TEXT NOT NULL,
                    edition_number TEXT,
                    edition_type TEXT NOT NULL,
                    original_url TEXT NOT NULL,
                    full_text TEXT NOT NULL,
                    collected_at TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    UNIQUE(source, original_url)
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_editions_hash
                ON editions(content_hash)
            """)

    def insert_edition(
        self,
        source: str,
        publication_date: str,
        edition_number: str,
        edition_type: str,
        original_url: str,
        full_text: str,
        collected_at: str,
        content_hash: str
    ) -> bool:
        
        with sqlite3.connect(self.db_path) as connection:
            cursor = connection.execute("""
                INSERT OR IGNORE INTO editions (
                    source,
                    publication_date,
                    edition_number,
                    edition_type,
                    original_url,
                    full_text,
                    collected_at,
                    content_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                source,
                publication_date,
                edition_number,
                edition_type,
                original_url,
                full_text,
                collected_at,
                content_hash
            ))
            return cursor.rowcount == 1

    def get_all_editions(self) -> list[dict]:
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("""
                SELECT *
                FROM editions
                ORDER BY publication_date, source
            """).fetchall()
            return [dict(row) for row in rows]
