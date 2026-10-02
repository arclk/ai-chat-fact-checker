import { X } from 'lucide-react';
import DocumentImage, { splitImageMarkers } from './DocumentImage';

function SourceModal({ source, onClose }) {
  if (!source) return null;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={e => e.stopPropagation()}>
        <div className="modal-header">
          <h3>[{source.id}] {source.name}</h3>
            <button 
            onClick={onClose}
            className="modal-close-btn"
            aria-label="Chiudi"
          >
            <X />
          </button>
        </div>
        <div className="modal-body">
          <div className="source-meta">
            {source.page && (
              <span className="page-badge">Pagina {source.page}</span>
            )}
            {source.topic && (
              <span className="topic-badge" title="Argomento dell'indice del documento da cui viene l'estratto">
                Argomento: {source.topic}
              </span>
            )}
            {source.confidence != null && (
              <span className="confidence-badge">
                Confidenza: {source.confidence}%
              </span>
            )}
          </div>
          <div className="source-content">
            {splitImageMarkers(source.content, source).map((part, index) => (
              typeof part === 'string'
                ? <span key={index}>{part}</span>
                : <DocumentImage key={index} image={part} />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export default SourceModal;