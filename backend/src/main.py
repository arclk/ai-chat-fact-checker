from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import asyncio
import logging

from src.api import auth, chat, conversations, documents, health
from src.config import settings
from src import database
from src.database import init_db, close_db
from src.services.document_service import reindex_stale_documents
from src.services.cache_service import cache_manager

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    await cache_manager.initialize()

    reindex_task = None
    if settings.REINDEX_ON_STARTUP:
        # in background: il caricamento del modello non deve ritardare l'avvio
        reindex_task = asyncio.create_task(_reindex())

    yield
    # Shutdown
    if reindex_task and not reindex_task.done():
        reindex_task.cancel()
    await cache_manager.cleanup()
    await close_db()


async def _reindex():
    try:
        count = await reindex_stale_documents(database.SessionLocal)
        if count:
            logger.info("Indicizzati %d documenti", count)
    except Exception:
        logger.exception("Indicizzazione dei documenti all'avvio non riuscita")
    
# Create app
app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    return {"message": "AI Chat Fact Checker Backend API", "version": "1.0.0"}

# Include routers
app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(conversations.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(documents.router, prefix="/api")