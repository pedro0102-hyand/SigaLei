from src.database.db import Database

def test_database_initialization(tmp_path):
    db_path = tmp_path / "test.db"
    database = Database(str(db_path))
    assert db_path.exists()
    assert database.get_all_editions() == []

def test_insert_edition(tmp_path):
    database = Database(str(tmp_path / "test.db"))
    inserted = database.insert_edition(
        source="macapa",
        publication_date="2026-11-27",
        edition_number="5423",
        edition_type="nao_identificado",
        original_url="https://example.com/diario.pdf",
        full_text="Conteudo do diario oficial.",
        collected_at="2026-11-28T13:00:00-03:00",
        content_hash="abc123"
    )
    assert inserted is True
    assert len(database.get_all_editions()) == 1

def test_duplicate_edition_is_ignored(tmp_path):
    database = Database(str(tmp_path / "test.db"))

    data = {
        "source": "fortaleza",
        "publication_date": "2026-11-27",
        "edition_number": "18446",
        "edition_type": "nao_identificado",
        "original_url": "https://example.com/18446.pdf",
        "full_text": "Conteudo do diario.",
        "collected_at": "2026-11-28T13:00:00-03:00",
        "content_hash": "abc123"
    }

    first_insert = database.insert_edition(**data)
    second_insert = database.insert_edition(**data)
    assert first_insert is True
    assert second_insert is False
    assert len(database.get_all_editions()) == 1
