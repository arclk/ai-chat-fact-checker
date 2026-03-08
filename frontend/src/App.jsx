import { useEffect, useState } from 'react';
import Chat from './components/Chat';
import Header from './components/Header';
import Sidebar from './components/Sidebar';
import DocumentsPanel from './components/DocumentsPanel';
import { useDocuments } from './hooks/useDocuments';
import { useConversations } from './hooks/useConversations';
import { updateConversation } from './services/api';
import './App.css';

function App() {
  const library = useDocuments();
  const chats = useConversations();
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
        <Sidebar
          conversations={chats.conversations}
          activeId={chats.activeId}
          loading={chats.loading}
          open={showSidebar}
          onSelect={selectConversation}
          onNew={newConversation}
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

export default App;
