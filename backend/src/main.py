from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging

from src.api import auth, chat, conversations, documents, health
from src.config import settings
from src import database
from src.database import init_db, close_db
from src.services import wiki_service
from src.services.cache_service import cache_manager

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    await cache_manager.initialize()

    # in background: i wiki dei documenti caricati senza un modello, o rimasti a metà
    wiki_service.schedule(database.SessionLocal)

    yield
    # Shutdown
    wiki_service.stop()
    await cache_manager.cleanup()
    await close_db()
    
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