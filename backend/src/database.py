import logging
from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy import event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from src.config import settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


engine: AsyncEngine | None = None
SessionLocal: async_sessionmaker[AsyncSession] | None = None


def _enable_sqlite_foreign_keys(dbapi_connection, _record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def configure(url: str | None = None) -> None:
    """Crea engine e session factory. Richiamabile nei test con un altro URL."""
    global engine, SessionLocal
    url = url or settings.DATABASE_URL
    parsed = make_url(url)

    if parsed.get_backend_name() == "sqlite" and parsed.database and parsed.database != ":memory:":
        Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)

    engine = create_async_engine(url, echo=settings.DEBUG and settings.DB_ECHO)
    if parsed.get_backend_name() == "sqlite":
        event.listen(engine.sync_engine, "connect", _enable_sqlite_foreign_keys)
    SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


def _add_missing_columns(conn) -> None:
    """Aggiunge alle tabelle esistenti le nuove colonne nullable dei modelli.

    Non ci sono migrazioni: create_all crea le tabelle nuove ma non modifica quelle
    esistenti, così un database creato da una versione precedente resta utilizzabile."""
    inspector = inspect(conn)
    for table in Base.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        existing = {column["name"] for column in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing:
                continue
            if not column.nullable:
                logger.warning(
                    "Colonna %s.%s mancante e non nullable: ricrea il database",
                    table.name, column.name,
                )
                continue
            column_type = column.type.compile(dialect=conn.dialect)
            conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {column_type}'))
            logger.info("Aggiunta la colonna %s.%s", table.name, column.name)


async def init_db() -> None:
    if engine is None:
        configure()
    # Importa i modelli per registrarli nei metadata
    from src.models import db_models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)


async def close_db() -> None:
    if engine is not None:
        await engine.dispose()


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
