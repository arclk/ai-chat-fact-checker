# AI Chat with Fact-Checking

Chat assistant che risponde alle domande e permette di verificare ogni affermazione sui propri documenti PDF: le risposte di Claude citano gli estratti da cui provengono con marcatori `[n]` cliccabili, che aprono il passaggio originale con pagina e punteggio di pertinenza.

## ✨ Funzionalità

- **Risposte generate da Claude** (Anthropic) con citazioni `[n]` cliccabili verso gli estratti dei documenti
- **Streaming**: la risposta compare man mano che viene scritta (Server-Sent Events)
- **Fact-checking**: come fonti vengono mostrati solo gli estratti effettivamente citati, con documento, pagina e pertinenza
- **Immagini nelle risposte**: al caricamento Claude descrive le immagini dei PDF (screenshot, schemi, foto) e la descrizione viene indicizzata con il testo; le risposte mostrano le immagini subito dopo il passaggio a cui si riferiscono, così una procedura si segue passo per passo con il suo screenshot
- **Wiki dei documenti al posto degli embedding**: dopo il caricamento Claude scrive l'indice degli argomenti di ogni documento (procedure, problemi, avvertenze, impostazioni), con sinonimi, domande tipiche e i passaggi originali che li coprono; a ogni domanda sceglie gli argomenti pertinenti alla luce della conversazione. Chi risponde legge il testo originale del PDF, che resta la fonte citata
- **Domande di follow-up**: "poi?" o "non ho capito" restano sull'argomento della conversazione
- **Manuali in più lingue**: il wiki indicizza una sola versione (l'italiano se c'è), così le traduzioni non finiscono tra gli estratti
- **Estrazione di testo e immagini dai PDF** nell'ordine di lettura, con suddivisione in chunk sovrapposti e numero di pagina per ogni estratto
- **Libreria documenti**: i PDF si caricano una volta sola e si sceglie su quali verificare ogni conversazione (nessuna selezione = tutta la libreria)
- **Chat multiple** con titolo automatico, rinomina ed eliminazione; ogni conversazione ricorda i propri documenti
- **Autenticazione** con account, password bcrypt e token JWT; ogni utente vede solo i propri dati
- **Database** SQLite (SQLAlchemy async) per utenti, conversazioni, messaggi, documenti, immagini e wiki
- **Cache** delle risposte: la stessa domanda sugli stessi documenti nella stessa conversazione non viene rigenerata
- **Rate limiting** per utente sulle domande e per IP su login/registrazione
- **Modalità demo** senza API key: le risposte vengono costruite dagli estratti, così l'app è provabile subito

## 🧱 Architettura

```
frontend/  React 18 + Vite
  components/   AuthPage, Workspace, Sidebar, Chat, Message, MarkdownAnswer,
                DocumentImage, SourceModal, DocumentsPanel
  hooks/        useConversations, useDocuments
  context/      AuthContext (token + utente corrente)

backend/   FastAPI + SQLAlchemy async
  api/          auth, chat (/query), conversations, documents, health
  services/
    pdf_service       testo e immagini di ogni pagina nell'ordine di lettura (PyMuPDF)
    image_service     descrizione delle immagini con Claude (vision) al caricamento
    chunking          chunk sovrapposti che mantengono il numero di pagina e le immagini
    wiki_service      indice degli argomenti di ogni documento, scritto da Claude in background
    retrieval         ricerca per parole chiave (BM25) per documenti senza wiki e modalità demo
    ai_service        retrieval -> prompt con estratti numerati -> LLM (in streaming) -> fonti citate
    llm/              provider Claude (Anthropic SDK), CLI di Claude Code e provider demo
```

Flusso di un documento: al caricamento si estraggono testo e immagini di ogni pagina; le immagini (escluse icone e decorazioni) vengono descritte da Claude usando il testo della pagina come contesto, e la descrizione entra nel testo nel punto in cui compare l'immagine, con un segnaposto `[[img:id|descrizione]]` che il chunking non spezza mai.

Dopo il caricamento, in background, Claude scrive il wiki del documento in due passi: dall'inizio di ogni pagina ricava un riassunto e le pagine da indicizzare (in un manuale tradotto, una sola lingua); poi legge il testo di quelle pagine, in parti elaborate in parallelo, e ne ricava le voci: titolo, riassunto, parole chiave con i sinonimi, domande tipiche e i chunk che le coprono.

Flusso di una domanda: se i documenti selezionati sono brevi il modello li riceve interi. Altrimenti Claude riceve l'indice dei wiki (in cache tra una domanda e l'altra) e la conversazione, e sceglie gli argomenti che servono; passano al modello i chunk originali di quegli argomenti. I documenti senza wiki (modalità demo, wiki in preparazione) e il caso in cui la scelta non riesce usano la ricerca per parole chiave, con i chunk vicini a quelli trovati. Gli estratti sono numerati nell'ordine dei documenti; il modello riceve gli estratti numerati, con le immagini indicate come `[img:n]` seguito dalla descrizione, e risponde citando gli estratti e inserendo il segnaposto delle immagini utili dopo il passaggio a cui si riferiscono. Il testo viene inoltrato al browser man mano che arriva; a risposta completa il backend salva domanda e risposta e restituisce come fonti solo gli estratti citati e le immagini inserite.

## 🚀 Quick Start

### Prerequisiti
- Node.js 20+
- Python 3.12+ con package manager uv (installa con ```curl -LsSf https://astral.sh/uv/install.sh | sh```)

### 1. Clone del repository
```bash
git clone https://github.com/arclk/ai-chat-fact-checker.git
cd ai-chat-fact-checker
```

### 2. Configurazione

```bash
cp backend/.env.example backend/.env
```

Per usare Claude imposta `ANTHROPIC_API_KEY` in `backend/.env`. Senza chiave il backend parte comunque in modalità demo.

In locale, se hai [Claude Code](https://claude.com/claude-code) installato e con il login fatto, puoi usare Claude anche senza API key impostando `LLM_PROVIDER=claude-cli`: il backend invia domande e immagini alla CLI `claude` in modalità non interattiva, senza strumenti né server MCP. È pensato solo per sviluppare sulla propria macchina: le richieste consumano i limiti del tuo abbonamento, non funziona nel container Docker e non va usato per servire altri utenti.

### 3a. Avvio in locale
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

### 3b. Avvio con Docker
```bash
docker compose up --build
```

Apri http://localhost:3000 nel browser, crea un account e carica un PDF dalla graffetta o dal pannello **Documenti**.

Per provare l'app ci sono tre documenti di esempio, con aziende, prodotti e dati inventati:

- [`examples/manuale.pdf`](examples/manuale.pdf): due pagine con uno screenshot per ogni passo. Chiedi *Come esporto il report delle vendite in PDF?* per vedere la risposta divisa in passi, ognuno con la sua immagine.
- [`examples/guida-registro-facile.pdf`](examples/guida-registro-facile.pdf): una guida utente di 19 pagine con 10 schermate, tabelle, codici di errore e FAQ. È abbastanza lunga da usare il wiki: prova *Come ripristino un backup?*, *Che cosa vuol dire l'errore E203?* seguita da *e invece E204?*, oppure *Quanti utenti posso avere con il piano Base?*.
- [`examples/manuale-dipendente-libeccio.pdf`](examples/manuale-dipendente-libeccio.pdf): il manuale del dipendente di un'azienda di logistica, 55 pagine con 20 figure tra schermate del portale interno, schemi, cartelli di sicurezza, planimetrie e un cedolino. Prova *Quanti giorni di ferie ho all'anno?* seguita da *e con quanto anticipo devo chiederne due settimane?*, *Lavoro in magazzino: dove devo andare se suona l'allarme?* oppure *Quanto mi rimborsano per una notte in albergo a Milano?* seguita da *e per la cena?*.

Apri http://localhost:8000/docs per la documentazione API (Swagger): il pulsante *Authorize* accetta email e password.

## ⚙️ Configurazione

Tutte le opzioni sono in [`backend/.env.example`](backend/.env.example). Le principali:

| Variabile | Default | Descrizione |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | – | Chiave API di Anthropic. Senza chiave si usa il provider demo |
| `LLM_PROVIDER` | `auto` | `auto`, `anthropic`, `claude-cli` (CLI di Claude Code, solo in locale) oppure `mock` |
| `LLM_MODEL` | `claude-opus-5-5` | Modello Claude usato per le risposte |
| `LLM_EFFORT` | `medium` | Profondità di ragionamento: `low`, `medium`, `high`, `xhigh`, `max` |
| `LLM_REFUSAL_FALLBACK` | `true` | Se il modello declina una richiesta, l'API riprova su un modello di fallback |
| `IMAGE_EXTRACTION` | `true` | Estrae le immagini dei PDF e le fa descrivere al modello (una chiamata per immagine) |
| `IMAGE_DESCRIPTION_MODEL` | `LLM_MODEL` | Modello per le descrizioni; ne basta uno veloce, es. `claude-haiku-5-5` |
| `MAX_IMAGES_PER_DOCUMENT` | `40` | Immagini descritte al massimo per documento |
| `WIKI_MODEL` | `LLM_MODEL` | Modello che scrive il wiki dei documenti |
| `WIKI_ROUTING_MODEL` | `LLM_MODEL` | Modello che sceglie gli argomenti a ogni domanda; ne basta uno veloce, es. `claude-haiku-5-5` |
| `WIKI_MAX_TOPICS` | `6` | Argomenti scelti al massimo per domanda |
| `RETRIEVAL_FULL_CONTEXT_CHARS` | `12000` | Sotto questa lunghezza (caratteri) i documenti selezionati vengono passati interi al modello |
| `RETRIEVAL_TOP_K` | `5` | Chunk trovati dalla ricerca per parole chiave (senza wiki), più quelli vicini |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/app.db` | Database SQLAlchemy async |
| `JWT_SECRET` | generato | Se vuoto viene generato e salvato in `data/.jwt_secret` |
| `RATE_LIMIT` | `60` | Domande al minuto per utente |

Lo schema del database viene creato all'avvio, comprese le tabelle nuove e le nuove colonne facoltative di quelle esistenti. Non ci sono migrazioni: per altre modifiche alle tabelle, in sviluppo basta eliminare `backend/data/app.db`.

Le immagini vengono estratte al caricamento: per averle nei documenti caricati prima di questa funzione, ricaricali. Senza API key le immagini compaiono comunque, ma con una descrizione generica che non aiuta la ricerca.

Il wiki dei documenti caricati in modalità demo, o rimasti a metà, viene scritto all'avvio successivo con un modello disponibile. Nel pannello **Documenti** un documento mostra "Indice in preparazione" finché il wiki non è pronto; nel frattempo è cercato per parole chiave. Il pulsante con il libro apre l'indice del documento: riassunto e argomenti, con pagine, parole chiave e domande tipiche, e una ricerca tra gli argomenti.

Il wiki è salvato nel database, nella colonna `wiki` della tabella `documents`: contiene solo riassunti e rimandi ai chunk, il testo resta nei chunk del documento. Le risposte date mentre un wiki era in preparazione non vengono riusate dalla cache quando è pronto.

## 🔌 API

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| `POST` | `/api/auth/register` | Crea un account e restituisce il token |
| `POST` | `/api/auth/login` | Login con email e password |
| `GET` | `/api/auth/me` | Utente corrente |
| `POST` | `/api/query` | Domanda: `{query, conversation_id?, document_ids?}` |
| `POST` | `/api/query/stream` | Come `/api/query`, con la risposta in streaming: eventi SSE `images` (se ci sono immagini), `delta`, poi `done` (o `error`) |
| `GET` / `POST` | `/api/conversations` | Elenco / creazione conversazioni |
| `GET` / `PATCH` / `DELETE` | `/api/conversations/{id}` | Dettaglio con messaggi, rinomina e selezione documenti, eliminazione |
| `GET` / `POST` | `/api/documents` | Libreria documenti / caricamento PDF |
| `GET` / `DELETE` | `/api/documents/{id}` | Dettaglio / eliminazione |
| `GET` | `/api/documents/{id}/file` | PDF originale |
| `GET` | `/api/documents/{id}/images/{image_id}` | Immagine estratta dal documento |
| `GET` | `/api/documents/{id}/wiki` | Wiki del documento: stato, riassunto e argomenti con le pagine che li coprono |
| `GET` | `/api/health` | Stato del servizio |

Tutti gli endpoint tranne auth e health richiedono `Authorization: Bearer <token>`.

## ✅ Roadmap

- [x] Integrazione LLM reale (Anthropic Claude)
- [x] Processing PDF con estrazione testo
- [x] Sezione dedicata per il caricamento documenti in modo da non doverli caricare per ogni messaggio
- [x] Chat multiple
- [x] Database
- [x] Autenticazione
- [x] Vector search per RAG (poi sostituita dal wiki dei documenti)
- [x] Wiki dei documenti scritto da Claude per il retrieval
- [x] Risposte in streaming
- [ ] OCR per PDF scansionati
- [ ] Migrazioni del database (Alembic)
