import { useState } from 'react';
import { ChevronDown, ChevronUp, Zap, Database, FileText } from 'lucide-react';
import MarkdownAnswer from './MarkdownAnswer';

function Message({ message, onSourceClick }) {
  const [showSources, setShowSources] = useState(false);
  const isUser = message.sender === 'user';
  const classes = ['message', isUser ? 'user' : 'assistant'];
  if (message.error) classes.push('error');
  if (message.streaming) classes.push('streaming');

  return (
    <div className={classes.join(' ')}>
      {/* Contenuto testuale del messaggio; in attesa del primo pezzo di risposta un indicatore */}
      {message.streaming && !message.text ? (
        <div className="loading">Sto pensando...</div>
      ) : (
        <div className="message-content">
          {isUser || message.error ? (
            message.text
          ) : (
            <MarkdownAnswer
              text={message.text}
              sources={message.sources}
              images={message.images}
              onSourceClick={onSourceClick}
            />
          )}
        </div>
      )}

      {/* File allegati - FUORI dal bubble del messaggio */}
      {message.files && message.files.length > 0 && (
        <div className="message-files">
          {message.files.map((file, idx) => (
            <div key={idx} className="message-file-item">
              <FileText size={14} className="file-icon" />
              <span className="file-name">{file.filename || file.name}</span>
            </div>
          ))}
        </div>
      )}

      {/* Indicatore Cache per messaggi assistant */}
      {!isUser && message.cached !== undefined && (
        <div className="message-meta">
          {message.cached ? (
            <span className="cache-indicator cached" title="Risposta dalla cache (veloce)">
              <Zap size={12} />
              <span>Cached</span>
            </span>
          ) : (
            <span className="cache-indicator not-cached" title="Risposta generata">
              <Database size={12} />
              <span>Generated</span>
            </span>
          )}
        </div>
      )}

      {/* Sources Section */}
      {message.sources && message.sources.length > 0 && (
        <div className="sources-section">
          <button 
            className="sources-toggle"
            onClick={() => setShowSources(!showSources)}
          >
            {showSources ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
            {message.sources.length} {message.sources.length === 1 ? "Source" : "Sources"}
          </button>
          
          {showSources && (
            <div className="sources-list">
              {message.sources.map((source) => (
                <button
                  key={source.id}
                  className="source-item"
                  onClick={() => onSourceClick(source)}
                >
                  <span className="source-number">{source.id}</span>
                  📄 {source.name}
                  {source.page && <span className="source-page">p. {source.page}</span>}
                  {source.confidence != null && <span className="confidence">{source.confidence}%</span>}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default Message;
