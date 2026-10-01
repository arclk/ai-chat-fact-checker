from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configurazione applicativa letta da variabili d'ambiente o file .env"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    APP_NAME: str = "AI Chat Fact Checker Backend"
    DEBUG: bool = False
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    # Database
    DATA_DIR: Path = Path("data")
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/app.db"
    DB_ECHO: bool = False

    # Autenticazione
    # Se vuoto viene generato e salvato in DATA_DIR/.jwt_secret
    JWT_SECRET: str | None = None
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 giorni
    BCRYPT_ROUNDS: int = 12

    # Files
    UPLOAD_DIR: Path = Path("uploads")
    MAX_FILE_SIZE: int = 10 * 1024 * 1024  # 10MB
    ALLOWED_EXTENSIONS: set[str] = {".pdf"}

    # Chunking
    CHUNK_SIZE: int = 1000  # caratteri
    CHUNK_OVERLAP: int = 200

    # Immagini dei PDF: estratte al caricamento, descritte dal modello e
    # mostrate nelle risposte accanto ai passaggi a cui si riferiscono
    IMAGE_EXTRACTION: bool = True
    IMAGE_MIN_SIZE: int = 64  # pixel: sotto questa misura sono icone o fregi
    MAX_IMAGES_PER_DOCUMENT: int = 40
    # Modello per le descrizioni (default: LLM_MODEL); ne basta uno veloce
    IMAGE_DESCRIPTION_MODEL: str | None = None
    IMAGE_DESCRIPTION_EFFORT: str | None = "low"  # None per non inviare il parametro
    IMAGE_DESCRIPTION_CONCURRENCY: int = 4  # descrizioni in parallelo

    # Embedding per la ricerca semantica
    EMBEDDING_PROVIDER: str = "local"  # local | hash
    EMBEDDING_MODEL: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    EMBEDDING_CACHE_DIR: Path | None = None  # default: DATA_DIR/models
    # All'avvio indicizza i documenti senza embedding del modello configurato
    REINDEX_ON_STARTUP: bool = True

    # Retrieval
    RETRIEVAL_TOP_K: int = 5  # estratti massimi passati al modello
    # Sotto questa soglia un estratto è scartato. Con il modello multilingue di default
    # i passaggi pertinenti stanno sopra ~0.25 e quelli scollegati sotto ~0.1
    RETRIEVAL_MIN_SCORE: float = 0.15
    RETRIEVAL_SEMANTIC_WEIGHT: float = 0.75  # peso della similarità semantica vs BM25
    # Se i documenti selezionati sono più corti di così (caratteri) il modello li riceve
    # interi invece dei soli estratti più pertinenti. 0 = usa sempre la ricerca
    RETRIEVAL_FULL_CONTEXT_CHARS: int = 12000

    # LLM
    # auto | anthropic | claude-cli | mock
    # claude-cli usa la CLI di Claude Code con il proprio login: solo per lo sviluppo in locale
    LLM_PROVIDER: str = "auto"
    CLAUDE_CLI_COMMAND: str = "claude"
    ANTHROPIC_API_KEY: str | None = None
    LLM_MODEL: str = "claude-opus-5-5"
    LLM_MAX_TOKENS: int = 16000
    LLM_EFFORT: str = "medium"  # low | medium | high | xhigh | max
    LLM_REFUSAL_FALLBACK: bool = True

    # Cache
    CACHE_TTL: int = 3600  # 1 ora

    # Rate limiting
    RATE_LIMIT: int = 60  # query al minuto per utente
    AUTH_RATE_LIMIT: int = 10  # tentativi di login/registrazione al minuto per IP


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
