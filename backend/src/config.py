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

    # Wiki dei documenti: al caricamento Claude scrive l'indice degli argomenti di ogni
    # documento, con i chunk che li coprono; a ogni domanda sceglie gli argomenti
    # pertinenti e il modello che risponde riceve il testo originale di quei chunk
    WIKI_AUTO_BUILD: bool = True  # costruisce in background i wiki mancanti, anche all'avvio
    WIKI_MODEL: str | None = None  # default: LLM_MODEL
    WIKI_EFFORT: str | None = "medium"
    WIKI_PART_CHARS: int = 40000  # testo letto da ogni chiamata (le parti vanno in parallelo)
    WIKI_CONCURRENCY: int = 3
    WIKI_ROUTING_MODEL: str | None = None  # default: LLM_MODEL; ne basta uno veloce
    WIKI_ROUTING_EFFORT: str | None = "low"
    WIKI_MAX_TOPICS: int = 6  # argomenti scelti al massimo per domanda
    WIKI_MAX_CONTEXT_CHARS: int = 30000  # testo massimo degli argomenti scelti

    # Ricerca per parole chiave (BM25): per i documenti senza wiki e in modalità demo
    RETRIEVAL_TOP_K: int = 5  # chunk trovati, a cui si aggiungono quelli vicini
    RETRIEVAL_MIN_SCORE: float = 0.15  # sotto questa soglia un chunk è scartato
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
