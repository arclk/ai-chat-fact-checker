import { useEffect, useState } from 'react';
import Chat from './Chat';
import Header from './Header';
import Sidebar from './Sidebar';
import DocumentsPanel from './DocumentsPanel';
import { useDocuments } from '../hooks/useDocuments';
import { useConversations } from '../hooks/useConversations';
import { useAuth } from '../context/AuthContext';
import { updateConversation, deleteConversation } from '../services/api';

// Area principale dell'app per l'utente autenticato
function Workspace() {
  const { user, logout } = useAuth();
  const library = useDocuments();
  const chats = useConversations(user.id);
  const [showDocuments, setShowDocuments] = useState(false);
  const [showSidebar, setShowSidebar] = useState(false);
  const [selectedIds, setSelectedIds] = useState([]);

  // Se un documento viene eliminato, toglilo anche dalla selezione
  useEffect(() => {
    const existing = new Set(library.documents.map((doc) => doc.id));
    setSelectedIds((ids) => {
      const kept = ids.filter((id) => existing.has(id));
      return kept.length === ids.length ? ids : kept;
    });
  }, [library.documents]);

  // La selezione viene salvata sulla conversazione attiva
  const changeSelection = (ids) => {
    setSelectedIds(ids);
    if (chats.activeId) {
      updateConversation(chats.activeId, { document_ids: ids }).catch((err) =>
        console.error('Impossibile salvare la selezione', err)
      );
    }
  };

  const selectConversation = (id) => {
    chats.setActiveId(id);
    setShowSidebar(false);
  };

  const renameConversation = async (id, title) => {
    try {
      await updateConversation(id, { title });
      chats.refresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const removeConversation = async (id) => {
    try {
      await deleteConversation(id);
      if (id === chats.activeId) newConversation();
      chats.refresh();
    } catch (err) {
      window.alert(err.message);
    }
  };

  const newConversation = () => {
    chats.setActiveId(null);
    setSelectedIds([]);
    setShowSidebar(false);
  };

  return (
    <div className="app">
      <Header
        documentsCount={library.documents.length}
        onToggleDocuments={() => setShowDocuments((v) => !v)}
        onToggleSidebar={() => setShowSidebar((v) => !v)}
      />
      <div className="app-body">
        {showSidebar && (
          <div className="sidebar-backdrop" onClick={() => setShowSidebar(false)} aria-hidden="true" />
        )}
        <Sidebar
          conversations={chats.conversations}
          activeId={chats.activeId}
          loading={chats.loading}
          open={showSidebar}
          onSelect={selectConversation}
          onNew={newConversation}
          onRename={renameConversation}
          onDelete={removeConversation}
          user={user}
          onLogout={logout}
        />
        <Chat
          conversationId={chats.activeId}
          conversation={chats.conversations.find((c) => c.id === chats.activeId)}
          library={library}
          selectedIds={selectedIds}
          onSelectionChange={changeSelection}
          onSelectionLoaded={setSelectedIds}
          onConversationCreated={(id) => chats.setActiveId(id)}
          onActivity={chats.refresh}
        />
        {showDocuments && (
          <DocumentsPanel
            library={library}
            selectedIds={selectedIds}
            onSelectionChange={changeSelection}
            onClose={() => setShowDocuments(false)}
          />
        )}
      </div>
    </div>
  );
}

export default Workspace;
