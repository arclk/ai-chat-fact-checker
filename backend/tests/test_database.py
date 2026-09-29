import asyncio
import sqlite3


def test_new_nullable_columns_are_added_to_existing_tables(tmp_path):
    """Un database creato da una versione precedente riceve le colonne nuove"""
    from src import database

    path = tmp_path / "vecchio.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE messages (id VARCHAR(36) PRIMARY KEY, conversation_id VARCHAR(64), "
            "role VARCHAR(16), content TEXT, sources JSON, cached BOOLEAN, created_at DATETIME)"
        )
        conn.execute("INSERT INTO messages (id, role, content) VALUES ('m1', 'assistant', 'Ciao')")

    database.configure(f"sqlite+aiosqlite:///{path}")
    asyncio.run(database.init_db())
    asyncio.run(database.close_db())

    with sqlite3.connect(path) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(messages)")}
        assert "images" in columns
        assert conn.execute("SELECT content, images FROM messages").fetchall() == [("Ciao", None)]
