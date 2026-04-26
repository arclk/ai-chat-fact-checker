import { useState } from 'react';
import { MessageSquare, MessageSquarePlus, Pencil, Trash2, Check, X, LogOut } from 'lucide-react';

function formatDate(iso) {
  const date = new Date(iso);
  const now = new Date();
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });
  }
  return date.toLocaleDateString('it-IT', { day: 'numeric', month: 'short' });
}

function ConversationItem({ conversation, active, onSelect, onRename, onDelete }) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState('');
  const displayTitle = conversation.title || 'Nuova conversazione';

  const startEditing = (e) => {
    e.stopPropagation();
    setTitle(displayTitle);
    setEditing(true);
  };

  const save = () => {
    const trimmed = title.trim();
    if (trimmed && trimmed !== conversation.title) onRename(conversation.id, trimmed);
    setEditing(false);
  };

  const handleDelete = (e) => {
    e.stopPropagation();
    if (window.confirm(`Eliminare la conversazione "${displayTitle}"?`)) {
      onDelete(conversation.id);
    }
  };

  if (editing) {
    return (
      <div className="conversation-item editing">
        <input
          className="rename-input"
          value={title}
          maxLength={200}
          autoFocus
          onChange={(e) => setTitle(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') save();
            if (e.key === 'Escape') setEditing(false);
          }}
        />
        <button className="icon-btn" onClick={save} aria-label="Salva titolo">
          <Check size={14} />
        </button>
        <button className="icon-btn" onClick={() => setEditing(false)} aria-label="Annulla">
          <X size={14} />
        </button>
      </div>
    );
  }

  return (
    <div
      className={`conversation-item ${active ? 'active' : ''}`}
      onClick={() => onSelect(conversation.id)}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === 'Enter' && onSelect(conversation.id)}
    >
      <MessageSquare size={16} className="conversation-icon" />
      <span className="conversation-title" title={displayTitle}>{displayTitle}</span>
      <span className="conversation-date">{formatDate(conversation.updated_at)}</span>
      <span className="conversation-actions">
        <button className="icon-btn" onClick={startEditing} aria-label="Rinomina">
          <Pencil size={14} />
        </button>
        <button className="icon-btn danger" onClick={handleDelete} aria-label="Elimina">
          <Trash2 size={14} />
        </button>
      </span>
    </div>
  );
}

function Sidebar({
  conversations, activeId, loading, onSelect, onNew, onRename, onDelete, open, user, onLogout,
}) {
  return (
    <nav className={`sidebar ${open ? 'open' : ''}`}>
      <button className="new-chat-btn sidebar-new" onClick={onNew}>
        <MessageSquarePlus size={18} />
        Nuova chat
      </button>

      <div className="conversation-list">
        {loading && <p className="panel-empty">Caricamento...</p>}
        {!loading && conversations.length === 0 && (
          <p className="panel-empty">Nessuna conversazione</p>
        )}
        {conversations.map((conversation) => (
          <ConversationItem
            key={conversation.id}
            conversation={conversation}
            active={conversation.id === activeId}
            onSelect={onSelect}
            onRename={onRename}
            onDelete={onDelete}
          />
        ))}
      </div>

      <div className="sidebar-footer">
        <span className="user-avatar">{user.email[0].toUpperCase()}</span>
        <span className="user-email" title={user.email}>{user.email}</span>
        <button className="icon-btn" onClick={onLogout} title="Esci" aria-label="Esci">
          <LogOut size={16} />
        </button>
      </div>
    </nav>
  );
}

export default Sidebar;
