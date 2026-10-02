import { useRef, useState } from 'react';
import { FileText, Upload, Trash2, ExternalLink, X, Loader2, BookOpen } from 'lucide-react';
import WikiModal from './WikiModal';
import { openDocumentFile } from '../services/api';

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function DocumentsPanel({ library, selectedIds, onSelectionChange, onClose }) {
  const { documents, loading, uploading, error, upload, remove } = library;
  const [dragging, setDragging] = useState(false);
  // Documento di cui è aperto l'indice degli argomenti
  const [wikiDocument, setWikiDocument] = useState(null);
  const fileInputRef = useRef();

  const handleFiles = (fileList) => {
    const files = Array.from(fileList).filter((f) => f.name.toLowerCase().endsWith('.pdf'));
    if (files.length > 0) handleUploadAndSelect(files);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    handleFiles(e.dataTransfer.files);
  };

  const toggle = (documentId) => {
    onSelectionChange(
      selectedIds.includes(documentId)
        ? selectedIds.filter((id) => id !== documentId)
        : [...selectedIds, documentId]
    );
  };

  const handleUploadAndSelect = async (files) => {
    const created = await upload(files);
    if (created.length > 0) onSelectionChange([...selectedIds, ...created.map((d) => d.id)]);
  };

  const handleDelete = (doc) => {
    if (window.confirm(`Eliminare "${doc.filename}" dalla libreria?`)) {
      remove(doc.id);
    }
  };

  return (
    <aside className="documents-panel">
      <div className="panel-header">
        <h2>Documenti</h2>
        <button className="icon-btn" onClick={onClose} aria-label="Chiudi pannello documenti">
          <X size={18} />
        </button>
      </div>

      <div
        className={`dropzone ${dragging ? 'dragging' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        role="button"
        tabIndex={0}
      >
        {uploading ? <Loader2 size={20} className="spin" /> : <Upload size={20} />}
        <span>{uploading ? 'Caricamento in corso...' : 'Trascina qui i PDF o clicca per caricarli'}</span>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf"
          multiple
          hidden
          onChange={(e) => { handleFiles(e.target.files); e.target.value = ''; }}
        />
      </div>

      {error && <div className="panel-error">{error}</div>}

      {documents.length > 0 && (
        <div className="selection-bar">
          <span>
            {selectedIds.length === 0
              ? 'Nessuna selezione: si usa tutta la libreria'
              : `${selectedIds.length} ${selectedIds.length === 1 ? 'selezionato' : 'selezionati'} per la chat`}
          </span>
          {selectedIds.length > 0 && (
            <button className="link-btn" onClick={() => onSelectionChange([])}>
              Deseleziona
            </button>
          )}
        </div>
      )}

      <div className="documents-list">
        {loading && <p className="panel-empty">Caricamento...</p>}
        {!loading && documents.length === 0 && (
          <p className="panel-empty">
            Nessun documento. Caricane uno per verificare le risposte sulle tue fonti.
          </p>
        )}
        {documents.map((doc) => (
          <label
            key={doc.id}
            className={`document-item ${selectedIds.includes(doc.id) ? 'selected' : ''}`}
          >
            <input
              type="checkbox"
              checked={selectedIds.includes(doc.id)}
              onChange={() => toggle(doc.id)}
            />
            <FileText size={18} className="document-icon" />
            <div className="document-info">
              <span className="document-name" title={doc.filename}>{doc.filename}</span>
              <span className="document-meta">
                {doc.page_count} {doc.page_count === 1 ? 'pagina' : 'pagine'} · {formatSize(doc.size)}
                {doc.image_count > 0 && ` · ${doc.image_count} ${doc.image_count === 1 ? 'immagine' : 'immagini'}`}
                {doc.chunk_count === 0 && ' · nessun testo estratto'}
              </span>
              {doc.chunk_count > 0 && doc.index_status === 'pending' && (
                <span
                  className="document-status"
                  title="Claude sta scrivendo l'indice degli argomenti. Nel frattempo il documento viene cercato per parole chiave"
                >
                  <Loader2 size={11} className="spin" /> Indice in preparazione
                </span>
              )}
              {doc.chunk_count > 0 && doc.index_status === 'failed' && (
                <span
                  className="document-warning"
                  title="L'indice degli argomenti non è stato creato: il documento viene cercato per parole chiave"
                >
                  Indice non disponibile
                </span>
              )}
            </div>
            {doc.chunk_count > 0 && (
              <button
                className="icon-btn"
                onClick={(e) => {
                  e.preventDefault();
                  setWikiDocument(doc);
                }}
                title="Indice degli argomenti"
                aria-label={`Indice degli argomenti di ${doc.filename}`}
              >
                <BookOpen size={16} />
              </button>
            )}
            <button
              className="icon-btn"
              onClick={(e) => {
                e.preventDefault();
                openDocumentFile(doc.id).catch((err) => window.alert(err.message));
              }}
              title="Apri PDF"
            >
              <ExternalLink size={16} />
            </button>
            <button
              className="icon-btn danger"
              onClick={(e) => { e.preventDefault(); handleDelete(doc); }}
              title="Elimina"
            >
              <Trash2 size={16} />
            </button>
          </label>
        ))}
      </div>

      {wikiDocument && (
        <WikiModal doc={wikiDocument} onClose={() => setWikiDocument(null)} />
      )}
    </aside>
  );
}

export default DocumentsPanel;
