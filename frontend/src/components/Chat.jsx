// ============= AGGIORNA src/components/Chat.jsx =============
// Aggiungi useRef per l'input e useEffect per gestire il focus

import { useState, useRef, useEffect } from 'react';
import Message from './Message';
import SourceModal from './SourceModal';
import { sendQuery, resetSession, clearSession, getSessionId } from '../services/api';
import { Send, Paperclip, X, MessageSquarePlus } from 'lucide-react';

function Chat() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [files, setFiles] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedSource, setSelectedSource] = useState(null);
  const [currentSessionId, setCurrentSessionId] = useState(getSessionId());
  
  // Refs
  const fileInputRef = useRef();
  const textInputRef = useRef();
  const messagesEndRef = useRef();

  // Auto-focus su mount e dopo ogni messaggio
  useEffect(() => {
    // Focus iniziale quando il componente si monta
    textInputRef.current?.focus();
  }, []);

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
    if (!input.trim() && files.length === 0) return;

    // Aggiungi messaggio utente
    const userMessage = {
      id: Date.now(),
      text: input,
      sender: 'user',
      files: [...files],
      sessionId: currentSessionId
    };
    setMessages([...messages, userMessage]);
    
    // Reset input
    const query = input;
    setInput('');
    setFiles([]);
    setLoading(true);

    try {
      // Chiama API
      const response = await sendQuery(query, files);
      
      // Aggiungi risposta AI
      setMessages(prev => [...prev, {
        id: Date.now() + 1,
        text: response.answer,
        sender: 'assistant',
        sources: response.sources,
        sessionId: response.session_id,
        cached: response.cached
      }]);
      
      // Aggiorna session ID se cambiato
      if (response.session_id !== currentSessionId) {
        setCurrentSessionId(response.session_id);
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
      // Focus verrà riportato automaticamente dall'useEffect sopra
    }
  };

  // Gestione tasto Enter con focus management
  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  // Funzione per iniziare nuova chat
  const startNewChat = async () => {
    const newSessionId = resetSession();
    setCurrentSessionId(newSessionId);
    setMessages([]);
    setFiles([]);
    setInput('');
    
    // Focus sull'input dopo reset
    setTimeout(() => {
    textInputRef.current?.focus();
    }, 100);
  };

  const handleFileSelect = (e) => {
    const selectedFiles = Array.from(e.target.files);
    setFiles([...files, ...selectedFiles]);
    e.target.value = '';
    
    // Mantieni focus sull'input di testo dopo selezione file
    textInputRef.current?.focus();
  };

  const removeFile = (index) => {
    setFiles(files.filter((_, i) => i !== index));
    // Mantieni focus sull'input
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

  // Gestione apertura/chiusura modal con focus
  const handleSourceClick = (source) => {
    setSelectedSource(source);
  };

  const handleCloseModal = () => {
    setSelectedSource(null);
    // Riporta focus all'input quando chiudi il modal
    setTimeout(() => {
      textInputRef.current?.focus();
    }, 100);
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
            onSourceClick={handleSourceClick}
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

      {/* File allegati */}
      {files.length > 0 && (
        <div className="attached-files">
          {files.map((file, idx) => (
            <div key={idx} className="file-tag" title={file.name}>
              <span className="file-icon">📎</span>
              <span className="file-name">
                {truncateFileName(file.name)}
              </span>
              <button 
                className="file-remove"
                onClick={() => removeFile(idx)}
                aria-label="Rimuovi file"
              >
                <X size={14} />
              </button>
            </div>
          ))}
        </div>
      )}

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
        >
          <Paperclip size={20} />
        </button>
        
        <input
          ref={textInputRef} // ← IMPORTANTE: collega il ref
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyPress={handleKeyPress}
          placeholder="Scrivi un messaggio..."
          disabled={loading}
          autoFocus // ← Auto-focus iniziale
        />
        
        <button 
          className="send-btn"
          onClick={handleSend}
          disabled={loading || (!input.trim())}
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
