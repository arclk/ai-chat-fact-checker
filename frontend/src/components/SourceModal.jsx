import { X } from 'lucide-react';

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
            <span className="confidence-badge">
              Confidenza: {source.confidence}%
            </span>
          </div>
          <div className="source-content">
            {source.content}
          </div>
        </div>
      </div>
    </div>
  );
}

export default SourceModal;