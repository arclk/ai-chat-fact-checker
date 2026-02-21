# AI Chat with Fact-Checking

Chat assistant con supporto PDF e fact-checking delle risposte tramite documenti di riferimento.

## 🚀 Quick Start

### Prerequisiti
- Node.js 18+
- Python 3.12+ con package manager uv (installa con ```curl -LsSf https://astral.sh/uv/install.sh | sh```)

### Startup

#### 1. Clone del repository
```bash
git clone https://github.com/arclk/ai-chat-fact-checker.git
cd ai-chat-fact-checker
```

#### 2a. Installazione e Avvio in locale
```bash
# Backend
cd backend
uv sync
uv run task dev

# Test
uv run task test

# Frontend
cd frontend
npm install
npm run dev
```

#### Configurazione

Copia `backend/.env.example` in `backend/.env`. Per usare Claude imposta `ANTHROPIC_API_KEY`: senza chiave il backend parte comunque con un provider demo offline che costruisce le risposte a partire dagli estratti dei documenti.

#### 2b. Avvio con Docker
```bash
docker-compose up --build
```

Apri http://localhost:3000 nel browser.

Apri http://localhost:8000/docs per documentazione API (Swagger).

## ✨ Funzionalità Sviluppate

- **Chat** con risposte contestualizzate
- **Fact-checking** con indicazione delle fonti e confidence score
- **Cache** per risposte istantanee: gli stessi messaggi comprensivi di file inviati nella stessa sessione non vengono rigenerati ma presi dalla cache
- **Gestione sessioni** per conversazioni separate
- **Rate Limiting** per controllo su richieste utenti
- **Risposte generate da Claude** con citazioni [n] cliccabili verso gli estratti dei documenti
- **Estrazione testo dai PDF** con suddivisione in chunk e numero di pagina per ogni fonte
- **Libreria documenti** per caricare i PDF una volta e scegliere su quali verificare le risposte
- **Database** SQLite (SQLAlchemy async) per conversazioni, messaggi e documenti


## 🚀 Sviluppi Futuri

- [x] Integrazione LLM reale (Anthropic Claude)
- [x] Processing PDF con estrazione testo
- [x] Sezione dedicata per il caricamento documenti in modo da non doverli caricare per ogni messaggio
- [ ] Chat multiple
- [x] Database
- [ ] Autenticazione
- [ ] Vector search per RAG

