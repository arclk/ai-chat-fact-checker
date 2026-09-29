import { useState, useRef, useEffect } from 'react';
import Message from './Message';
import SourceModal from './SourceModal';
import { streamQuery, getConversation, ApiError } from '../services/api';
import { Send, Paperclip, X, Loader2, ShieldCheck } from 'lucide-react';

// Messaggio salvato sul server -> formato usato dai componenti
function fromServer(message) {
  return {
    id: message.id,
    text: message.content,
    sender: message.role,
    sources: message.sources,
    images: message.images,
    cached: message.role === 'assistant' ? message.cached : undefined,
  };
}

function Chat({
  conversationId,
  conversation,
  library,
  selectedIds,
  onSelectionChange,
  onSelectionLoaded,
  onConversationCreated,
  onActivity,
}) {
  const [messages, setMessages] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [input, setInput] = useState('');
  const { documents, uploading, error: uploadError } = library;
  // Documenti selezionati per la verifica (vuoto = tutta la libreria)
  const selectedDocs = documents.filter(doc => selectedIds.includes(doc.id));
  const [loading, setLoading] = useState(false);
  const [selectedSource, setSelectedSource] = useState(null);

  // Refs
  const fileInputRef = useRef();
  const textInputRef = useRef();
  const messagesRef = useRef();
  // Altezza dei messaggi all'ultimo aggiornamento, per sapere se l'utente era in fondo
  const lastHeightRef = useRef(0);
  // Porta in fondo al prossimo aggiornamento (messaggio inviato, chat cambiata)
  const forceScrollRef = useRef(true);
  // Conversazione appena creata dal primo messaggio: non serve ricaricarla
  const justCreatedRef = useRef(null);
  // Conversazione visualizzata, per ignorare risposte arrivate dopo un cambio chat
  const activeRef = useRef(conversationId);

  // Carica i messaggi quando cambia la conversazione
  useEffect(() => {
    activeRef.current = conversationId;
    forceScrollRef.current = true;
    setSelectedSource(null);

    if (!conversationId) {
      setMessages([]);
      return;
    }
    if (justCreatedRef.current === conversationId) {
      justCreatedRef.current = null;
      return;
    }

    let cancelled = false;
    setLoadingHistory(true);
    getConversation(conversationId)
      .then((detail) => {
        if (cancelled) return;
        setMessages(detail.messages.map(fromServer));
        onSelectionLoaded(detail.document_ids);
      })
      .catch((error) => {
        if (cancelled) return;
        setMessages([{ id: 'load-error', text: error.message, sender: 'assistant', error: true }]);
      })
      .finally(() => {
        if (!cancelled) setLoadingHistory(false);
      });

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  // Auto-focus dopo che loading diventa false (risposta ricevuta)
  useEffect(() => {
    if (!loading && !selectedSource) {
      // Piccolo delay per assicurarsi che il DOM sia aggiornato
      setTimeout(() => {
        textInputRef.current?.focus();
      }, 100);
    }
  }, [loading, selectedSource]);

  // Auto-scroll mentre arrivano messaggi e testo, a meno che l'utente non sia
  // risalito a leggere: conta dov'era rispetto al contenuto prima dell'aggiornamento
  useEffect(() => {
    const el = messagesRef.current;
    if (!el) return;
    const wasAtBottom = el.scrollTop + el.clientHeight >= lastHeightRef.current - 80;
    if (forceScrollRef.current || wasAtBottom) {
      el.scrollTo({ top: el.scrollHeight, behavior: 'instant' });
      forceScrollRef.current = false;
    }
    lastHeightRef.current = el.scrollHeight;
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() || loading || uploading) return;

    // Messaggio utente + risposta vuota che si riempie man mano che arriva
    const replyId = `reply-${Date.now()}`;
    const userMessage = {
      id: Date.now(),
      text: input,
      sender: 'user',
      files: selectedDocs,
    };
    setMessages(prev => [
      ...prev,
      userMessage,
      { id: replyId, text: '', sender: 'assistant', streaming: true },
    ]);
    forceScrollRef.current = true;

    // Reset input
    const query = input;
    const documentIds = selectedDocs.map(doc => doc.id);
    setInput('');
    setLoading(true);

    // Se l'utente cambia chat nel frattempo la risposta viene comunque salvata,
    // ma non va mostrata nella chat aperta
    const sentFrom = conversationId;
    const updateReply = (update) => {
      if (activeRef.current !== sentFrom) return;
      setMessages(prev => prev.map(m => (m.id === replyId ? { ...m, ...update(m) } : m)));
    };

    try {
      const response = await streamQuery(query, {
        conversationId,
        documentIds,
        onImages: (images) => updateReply(() => ({ images })),
        onDelta: (text) => updateReply(m => ({ text: m.text + text })),
      });
      onActivity();

      // Testo definitivo e fonti citate, che rendono cliccabili i marcatori [n].
      // L'id resta quello provvisorio: cambiare la key rimonterebbe il messaggio.
      updateReply(() => ({
        text: response.answer,
        sources: response.sources,
        images: response.images,
        cached: response.cached,
        streaming: false,
      }));

      if (!sentFrom && activeRef.current === sentFrom) {
        justCreatedRef.current = response.conversation_id;
        onConversationCreated(response.conversation_id);
      }
    } catch (error) {
      console.error('Error:', error);
      updateReply(() => ({
        text: error instanceof ApiError ? error.message : 'Errore nella comunicazione con il server.',
        error: true,
        streaming: false,
      }));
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
      {/* Titolo conversazione */}
      <div className="chat-header">
        <h2 className="chat-title">
          {conversation?.title || 'Nuova conversazione'}
        </h2>
      </div>

      {/* Messages */}
      <div className="messages" ref={messagesRef}>
        {loadingHistory && <div className="loading">Caricamento conversazione...</div>}
        {!loadingHistory && messages.length === 0 && !loading && (
          <div className="empty-chat">
            <ShieldCheck size={40} />
            <h3>Chiedi e verifica</h3>
            <p>
              Carica i tuoi PDF dalla graffetta o dal pannello Documenti: ogni risposta
              riporta le citazioni [n] agli estratti da cui proviene.
            </p>
          </div>
        )}
        {messages.map(msg => (
          <Message
            key={msg.id}
            message={msg}
            onSourceClick={setSelectedSource}
          />
        ))}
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
