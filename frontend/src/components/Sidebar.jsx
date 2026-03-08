import { MessageSquare, MessageSquarePlus } from 'lucide-react';

function formatDate(iso) {
  const date = new Date(iso);
  const now = new Date();
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });
  }
  return date.toLocaleDateString('it-IT', { day: 'numeric', month: 'short' });
}

function Sidebar({ conversations, activeId, loading, onSelect, onNew, open }) {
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
          <button
            key={conversation.id}
            className={`conversation-item ${conversation.id === activeId ? 'active' : ''}`}
            onClick={() => onSelect(conversation.id)}
          >
            <MessageSquare size={16} className="conversation-icon" />
            <span className="conversation-title">
              {conversation.title || 'Nuova conversazione'}
            </span>
            <span className="conversation-date">{formatDate(conversation.updated_at)}</span>
          </button>
        ))}
      </div>
    </nav>
  );
}

export default Sidebar;
