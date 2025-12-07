import ReactMarkdown from 'react-markdown';

const CITATION_RE = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

// Trasforma i marcatori [n] in link speciali "#source-n" che il renderer
// converte in pulsanti. I numeri senza fonte corrispondente restano testo.
function linkCitations(text, sourceIds) {
  return text.replace(CITATION_RE, (match, group) => {
    const ids = group.split(',').map((n) => n.trim());
    if (!ids.every((id) => sourceIds.has(Number(id)))) return match;
    return ids.map((id) => `[${id}](#source-${id})`).join('');
  });
}

function MarkdownAnswer({ text, sources = [], onSourceClick }) {
  const byId = new Map(sources.map((s) => [s.id, s]));
  const content = linkCitations(text, new Set(byId.keys()));

  return (
    <ReactMarkdown
      components={{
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
