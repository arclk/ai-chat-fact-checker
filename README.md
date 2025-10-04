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


## 🚀 Sviluppi Futuri

- [ ] Integrazione LLM reale (OpenAI/Anthropic)
- [ ] Processing PDF con estrazione testo
- [ ] Sezione dedicata per il caricamento documenti in modo da non doverli caricare per ogni messaggio
- [ ] Chat multiple
- [ ] Database
- [ ] Autenticazione
- [ ] Vector search per RAG

