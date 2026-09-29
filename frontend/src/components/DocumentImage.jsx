import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';
import { getImageUrl } from '../services/api';

// Segnaposto di un'immagine nel testo di un estratto: [[img:<id>|<descrizione>]]
const MARKER_RE = /\[\[img:([0-9a-f-]+)\|([^\]]*)\]\]/g;

// Divide il testo di un estratto in testo e immagini.
// source: { document_id, name, page } dell'estratto da cui viene il testo.
export function splitImageMarkers(text, source) {
  const parts = [];
  let last = 0;
  for (const match of text.matchAll(MARKER_RE)) {
    if (match.index > last) parts.push(text.slice(last, match.index));
    parts.push({
      image_id: match[1],
      description: match[2],
      document_id: source.document_id,
      filename: source.name,
      page: source.page,
    });
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

// Immagine di un documento: miniatura con didascalia che si ingrandisce al clic.
// È fatta di <span> perché compare anche dentro paragrafi ed elenchi.
function DocumentImage({ image }) {
  const [url, setUrl] = useState(null);
  const [failed, setFailed] = useState(false);
  const [zoomed, setZoomed] = useState(false);

  useEffect(() => {
    let active = true;
    setUrl(null);
    setFailed(false);
    getImageUrl(image.document_id, image.image_id)
      .then((objectUrl) => active && setUrl(objectUrl))
      .catch(() => active && setFailed(true));
    return () => {
      active = false;
    };
  }, [image.document_id, image.image_id]);

  useEffect(() => {
    if (!zoomed) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        setZoomed(false);
      }
    };
    window.addEventListener('keydown', onKeyDown, true);
    return () => window.removeEventListener('keydown', onKeyDown, true);
  }, [zoomed]);

  const caption = `${image.filename}${image.page ? `, p. ${image.page}` : ''}`;

  return (
    <span className="doc-image">
      <button
        type="button"
        className="doc-image-frame"
        onClick={() => setZoomed(true)}
        disabled={!url}
        title={image.description}
        aria-label={`Ingrandisci immagine: ${image.description}`}
      >
        {url ? (
          <img src={url} alt={image.description} />
        ) : (
          <span className="doc-image-placeholder">
            {failed ? 'Immagine non disponibile' : 'Caricamento immagine…'}
          </span>
        )}
      </button>
      <span className="doc-image-caption">{caption}</span>

      {zoomed && createPortal(
        <div className="modal-overlay image-lightbox" onClick={() => setZoomed(false)}>
          <figure className="lightbox-content" onClick={(e) => e.stopPropagation()}>
            <button className="lightbox-close" onClick={() => setZoomed(false)} aria-label="Chiudi">
              <X size={20} />
            </button>
            <img src={url} alt={image.description} />
            <figcaption>
              <strong>{caption}</strong>
              <span>{image.description}</span>
            </figcaption>
          </figure>
        </div>,
        document.body,
      )}
    </span>
  );
}

export default DocumentImage;
