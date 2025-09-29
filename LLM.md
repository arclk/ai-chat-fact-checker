## Utilizzo LLM

Ho usato l'app desktop di Claude con modello Opus 4.1

### Iterazioni

---

Ciao mi puoi implementare un frontend in React con queste particolari specifiche:
- Chat per interagire con il modello AI
- Un meccanismo per permettere all'utente di allegare documenti PDF alla domanda
- Sotto la risposta un bottone con una scritta Sources espandibile che faccia vedere le risorse da cui è stata presa e quando si clicca su una risorsa si apre un Modal con all'interno il nome del documento ed il testo rilevante in modo che l'utente possa confrontare facilmente le affermazioni nella risposta del chatbot con le informazioni contenute nei documenti di riferimento

Il frontendo deve comunicare con un backend scritto in FastAPI tramite endpoint /api/query che risponde con questa struttura json:
```json
{
    "answer": "Risposta",
    "sources": [
        {
            "id": 1,
            "name": "name.pdf", 
            "confidence": 79.2, 
            "content": "Contenuto rilevante estratto"
        }
    ],
    "session_id": "id della sessione",
    "cached": false //se la risposta è cachata
}
```

---

Me la puoi dividere in componenti che poi posso riutilizzare per non buttare l'MVP ma costruirci sopra. La struttura deve essere semplice e non articolata.

---

Una volta caricato il file in chat non riesco a rimuoverlo, aggiungi una piccola X vicino ad ogni file.

---

Inseriscimi un indicatore per le risposte cachate

---

Dopo ogni messaggio inviato fai tornare il focus sull'input area senza doverci cliccare ogni volta

---

