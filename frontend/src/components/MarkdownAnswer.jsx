import ReactMarkdown from 'react-markdown';
import DocumentImage from './DocumentImage';

const CITATION_RE = /\[(\d+(?:\s*,\s*\d+)*)\]/g;
const IMAGE_RE = /\[img:\s*(\d+)\s*\]/gi;
// Segnaposto di un'immagine non ancora arrivato per intero durante lo streaming
const PARTIAL_IMAGE_RE = /\[i(?:m(?:g(?::\s*\d*)?)?)?$/i;

// Trasforma i segnaposto [img:n] in immagini markdown "#image-n", che il
// renderer mostra al loro posto. I segnaposto senza immagine vengono tolti.
function linkImages(text, imageIds) {
  return text
    .replace(PARTIAL_IMAGE_RE, '')
    .replace(IMAGE_RE, (match, id) => (imageIds.has(Number(id)) ? `![](#image-${id})` : ''));
}

// Trasforma i marcatori [n] in link speciali "#source-n" che il renderer
// converte in pulsanti. I numeri senza fonte corrispondente restano testo.
function linkCitations(text, sourceIds) {
  return text.replace(CITATION_RE, (match, group) => {
    const ids = group.split(',').map((n) => n.trim());
    if (!ids.every((id) => sourceIds.has(Number(id)))) return match;
    return ids.map((id) => `[${id}](#source-${id})`).join('');
  });
}

function MarkdownAnswer({ text, sources = [], images = [], onSourceClick }) {
  const byId = new Map(sources.map((s) => [s.id, s]));
  const imagesById = new Map(images.map((image) => [image.id, image]));
  const content = linkCitations(linkImages(text, new Set(imagesById.keys())), new Set(byId.keys()));

  return (
    <ReactMarkdown
      components={{
        img({ src, alt }) {
          if (src?.startsWith('#image-')) {
            const image = imagesById.get(Number(src.slice('#image-'.length)));
            return image ? <DocumentImage image={image} /> : null;
          }
          return <img src={src} alt={alt} />;
        },
        a({ href, children }) {
          if (href?.startsWith('#source-')) {
            const source = byId.get(Number(href.slice('#source-'.length)));
            return (
              <button
                type="button"
                className="citation"
                title={`${source.name}${source.page ? `, p. ${source.page}` : ''}`}
                onClick={() => onSourceClick(source)}
              >
                {children}
              </button>
            );
          }
          return (
            <a href={href} target="_blank" rel="noopener noreferrer">
              {children}
            </a>
          );
        },
      }}
    >
      {content}
    </ReactMarkdown>
  );
}

export default MarkdownAnswer;
