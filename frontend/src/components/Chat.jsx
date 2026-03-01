import { useState, useRef, useEffect } from 'react';
import Message from './Message';
import SourceModal from './SourceModal';
import { sendQuery, resetSession, getSessionId } from '../services/api';
import { Send, Paperclip, X, MessageSquarePlus, Loader2 } from 'lucide-react';

function Chat({ library, selectedIds, onSelectionChange }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const { documents, uploading, error: uploadError } = library;
  // Documenti selezionati per la verifica (vuoto = tutta la libreria)
  const selectedDocs = documents.filter(doc => selectedIds.includes(doc.id));
  const [loading, setLoading] = useState(false);
  const [selectedSource, setSelectedSource] = useState(null);
  const [currentSessionId, setCurrentSessionId] = useState(getSessionId());

  // Refs
  const fileInputRef = useRef();
  const textInputRef = useRef();
  const messagesEndRef = useRef();

  // Auto-focus dopo che loading diventa false (risposta ricevuta)
  useEffect(() => {
    if (!loading && !selectedSource) {
      // Piccolo delay per assicurarsi che il DOM sia aggiornato
      setTimeout(() => {
        textInputRef.current?.focus();
      }, 100);
    }
  }, [loading, selectedSource]);

  // Auto-scroll ai nuovi messaggi
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() || loading || uploading) return;

    // Aggiungi messaggio utente
    const userMessage = {
      id: Date.now(),
      text: input,
      sender: 'user',
      files: selectedDocs,
      sessionId: currentSessionId
    };
    setMessages(prev => [...prev, userMessage]);

    // Reset input
    const query = input;
    const documentIds = selectedDocs.map(doc => doc.id);
    setInput('');
    setLoading(true);

    try {
      const response = await sendQuery(query, documentIds);

      // Aggiungi risposta AI
      setMessages(prev => [...prev, {
        id: Date.now() + 1,
        text: response.answer,
        sender: 'assistant',
        sources: response.sources,
        sessionId: response.conversation_id,
        cached: response.cached
      }]);

      // Aggiorna session ID se cambiato
      if (response.conversation_id !== currentSessionId) {
        setCurrentSessionId(response.conversation_id);
      }
    } catch (error) {
      console.error('Error:', error);
      setMessages(prev => [...prev, {
        id: Date.now() + 1,
        text: error.status ? error.message : 'Errore nella comunicazione con il server.',
        sender: 'assistant',
        error: true
      }]);
    } finally {
      setLoading(false);
    }
  };

  // Invio con Enter (Shift+Enter non invia)
  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  // Funzione per iniziare nuova chat
  const startNewChat = () => {
    const newSessionId = resetSession();
    setCurrentSessionId(newSessionId);
    setMessages([]);
    onSelectionChange([]);
    setInput('');
    setTimeout(() => textInputRef.current?.focus(), 100);
  };

  // I file vengono caricati nella libreria e selezionati per la conversazione
  const handleFileSelect = async (e) => {
    const selectedFiles = Array.from(e.target.files);
    e.target.value = '';
    if (selectedFiles.length === 0) return;

    const created = await library.upload(selectedFiles);
    onSelectionChange([...selectedIds, ...created.map(doc => doc.id)]);
    textInputRef.current?.focus();
  };

  const deselect = (documentId) => {
    onSelectionChange(selectedIds.filter(id => id !== documentId));
    textInputRef.current?.focus();
  };

  const truncateFileName = (name, maxLength = 30) => {
    if (name.length <= maxLength) return name;
    const extension = name.split('.').pop();
    const nameWithoutExt = name.substring(0, name.lastIndexOf('.'));
    const maxNameLength = maxLength - extension.length - 4;
    if (maxNameLength > 0) {
      return `${nameWithoutExt.substring(0, maxNameLength)}...${extension}`;
    }
    return `${name.substring(0, maxLength - 3)}...`;
  };

  const handleCloseModal = () => {
    setSelectedSource(null);
    setTimeout(() => textInputRef.current?.focus(), 100);
  };

  return (
    <div className="chat-container">
      {/* Header con info sessione */}
      <div className="chat-header">
        <div className="session-info">
          <span className="session-label">Sessione:</span>
          <span className="session-id" title={currentSessionId}>
            {currentSessionId}
          </span>
        </div>
        <button
          className="new-chat-btn"
          onClick={startNewChat}
          title="Nuova conversazione"
        >
          <MessageSquarePlus size={18} />
          Nuova Chat
        </button>
      </div>

      {/* Messages */}
      <div className="messages">
        {messages.map(msg => (
          <Message
            key={msg.id}
            message={msg}
            onSourceClick={setSelectedSource}
          />
        ))}
        {loading && (
          <div className="message assistant">
            <div className="loading">Sto pensando...</div>
          </div>
        )}
        {/* Elemento invisibile per auto-scroll */}
        <div ref={messagesEndRef} />
      </div>

      {/* Documenti usati per la verifica */}
      <div className="attached-files">
        <span className="scope-label">Verifica su:</span>
        {selectedDocs.length === 0 && !uploading && (
          <span className="scope-all">
            {documents.length > 0
              ? `tutta la libreria (${documents.length} ${documents.length === 1 ? 'documento' : 'documenti'})`
              : 'nessun documento caricato'}
          </span>
        )}
        {selectedDocs.map(doc => (
          <div key={doc.id} className="file-tag" title={doc.filename}>
            <span className="file-icon">📎</span>
            <span className="file-name">
              {truncateFileName(doc.filename)}
            </span>
            <button
              className="file-remove"
              onClick={() => deselect(doc.id)}
              aria-label="Non usare questo documento"
            >
              <X size={14} />
            </button>
          </div>
        ))}
        {uploading && (
          <div className="file-tag uploading">
            <Loader2 size={14} className="spin" />
            <span className="file-name">Caricamento...</span>
          </div>
        )}
        {uploadError && <span className="upload-error">{uploadError}</span>}
      </div>

      {/* Input */}
      <div className="chat-input">
        <input
          type="file"
          ref={fileInputRef}
          onChange={handleFileSelect}
          accept=".pdf"
          multiple
          hidden
        />

        <button
          className="attach-btn"
          onClick={() => fileInputRef.current?.click()}
          title="Allega PDF"
          disabled={uploading}
        >
          <Paperclip size={20} />
        </button>

        <input
          ref={textInputRef}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Scrivi un messaggio..."
          disabled={loading}
          autoFocus
        />

        <button
          className="send-btn"
          onClick={handleSend}
          disabled={loading || uploading || !input.trim()}
          title="Invia messaggio"
        >
          <Send size={20} />
        </button>
      </div>

      {/* Modal Fonti */}
      {selectedSource && (
        <SourceModal
          source={selectedSource}
          onClose={handleCloseModal}
        />
      )}
    </div>
  );
}

export default Chat;
