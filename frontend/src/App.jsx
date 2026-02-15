import { useEffect, useState } from 'react';
import Chat from './components/Chat';
import Header from './components/Header';
import DocumentsPanel from './components/DocumentsPanel';
import { useDocuments } from './hooks/useDocuments';
import './App.css';

function App() {
  const library = useDocuments();
  const [showDocuments, setShowDocuments] = useState(false);
  const [selectedIds, setSelectedIds] = useState([]);

  // Se un documento viene eliminato, toglilo anche dalla selezione
  useEffect(() => {
    const existing = new Set(library.documents.map((doc) => doc.id));
    setSelectedIds((ids) => {
      const kept = ids.filter((id) => existing.has(id));
      return kept.length === ids.length ? ids : kept;
    });
  }, [library.documents]);

  return (
    <div className="app">
      <Header
        documentsCount={library.documents.length}
        onToggleDocuments={() => setShowDocuments((v) => !v)}
      />
      <div className="app-body">
        <Chat
          library={library}
          selectedIds={selectedIds}
          onSelectionChange={setSelectedIds}
        />
        {showDocuments && (
          <DocumentsPanel
            library={library}
            selectedIds={selectedIds}
            onSelectionChange={setSelectedIds}
            onClose={() => setShowDocuments(false)}
          />
        )}
      </div>
    </div>
  );
}

export default App;
