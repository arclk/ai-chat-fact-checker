import { useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { Loader2, Search, X } from 'lucide-react';
import { getDocumentWiki } from '../services/api';

// Pagine come intervalli leggibili: [3, 4, 5, 9] -> "pp. 3-5, 9"
export function formatPages(pages) {
  if (!pages.length) return '';
  const ranges = [];
  let start = pages[0];
  let prev = pages[0];
  for (const page of [...pages.slice(1), null]) {
    if (page === prev + 1) {
      prev = page;
      continue;
    }
    ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
    start = page;
    prev = page;
  }
  return `${pages.length === 1 ? 'p.' : 'pp.'} ${ranges.join(', ')}`;
}

const STATUS_TEXT = {
  pending: "Claude sta ancora scrivendo l'indice di questo documento. Nel frattempo il documento viene cercato per parole chiave.",
  failed: "Non è stato possibile creare l'indice di questo documento: viene cercato per parole chiave.",
  keywords: "Senza un modello disponibile l'indice non viene creato: il documento viene cercato per parole chiave.",
};

// Il wiki di un documento: riassunto e argomenti scritti da Claude, con le pagine
// che li coprono. È l'indice usato per scegliere gli estratti a ogni domanda.
// Va nel body: il pannello documenti su mobile crea un contesto di posizionamento
// che taglierebbe la finestra.
function WikiModal({ doc, onClose }) {
  const [wiki, setWiki] = useState(null);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState('');

  useEffect(() => {
    let active = true;
    getDocumentWiki(doc.id)
      .then((data) => active && setWiki(data))
      .catch((err) => active && setError(err.message));
    return () => {
      active = false;
    };
  }, [doc.id]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  // Ricerca su titolo, riassunto, parole chiave e domande: tutte le parole devono esserci
  const topics = useMemo(() => {
    if (!wiki) return [];
    const terms = filter.toLowerCase().split(/\s+/).filter(Boolean);
    if (terms.length === 0) return wiki.topics;
    return wiki.topics.filter((topic) => {
      const text = [topic.title, topic.summary, ...topic.keywords, ...topic.questions].join(' ').toLowerCase();
      return terms.every((term) => text.includes(term));
    });
  }, [wiki, filter]);

  return createPortal(
    <div className="modal-overlay" onClick={onClose}>
      <div
        className="modal wiki-modal"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="wiki-title"
      >
        <div className="modal-header">
          <h3 id="wiki-title">Indice di {doc.filename}</h3>
          <button onClick={onClose} className="modal-close-btn" aria-label="Chiudi">
            <X />
          </button>
        </div>
        <div className="modal-body">
          {error && <p className="wiki-note">{error}</p>}
          {!wiki && !error && (
            <p className="wiki-note"><Loader2 size={14} className="spin" /> Caricamento dell'indice…</p>
          )}
          {wiki && wiki.status !== 'ready' && <p className="wiki-note">{STATUS_TEXT[wiki.status]}</p>}

          {wiki?.status === 'ready' && (
            <>
              {wiki.summary && <p className="wiki-summary">{wiki.summary}</p>}
              <p className="wiki-stats">
                {wiki.topics.length} argomenti
                {wiki.languages.length > 0 && ` · lingua indicizzata: ${wiki.languages.join(', ')}`}
              </p>
              <label className="wiki-search">
                <Search size={15} />
                <input
                  type="search"
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                  placeholder="Cerca un argomento, una parola o una domanda"
                  aria-label="Cerca negli argomenti"
                  autoFocus
                />
              </label>
              {filter && (
                <p className="wiki-stats">{topics.length} di {wiki.topics.length} argomenti</p>
              )}
              <ul className="wiki-topics">
                {topics.map((topic, index) => (
                  <li key={index} className="wiki-topic">
                    <div className="wiki-topic-header">
                      <strong>{topic.title}</strong>
                      {topic.pages.length > 0 && <span className="page-badge">{formatPages(topic.pages)}</span>}
                    </div>
                    {topic.summary && <p className="wiki-topic-summary">{topic.summary}</p>}
                    {topic.keywords.length > 0 && (
                      <div className="wiki-keywords">
                        {topic.keywords.map((keyword, i) => <span key={i}>{keyword}</span>)}
                      </div>
                    )}
                    {topic.questions.length > 0 && (
                      <ul className="wiki-questions">
                        {topic.questions.map((question, i) => <li key={i}>{question}</li>)}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
              {topics.length === 0 && <p className="wiki-note">Nessun argomento corrisponde alla ricerca.</p>}
            </>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}

export default WikiModal;
