import { useState } from 'react';
import Chat from './components/Chat';
import Header from './components/Header';
import DocumentsPanel from './components/DocumentsPanel';
import { useDocuments } from './hooks/useDocuments';
import './App.css';

function App() {
  const library = useDocuments();
  const [showDocuments, setShowDocuments] = useState(false);

  return (
    <div className="app">
      <Header
        documentsCount={library.documents.length}
        onToggleDocuments={() => setShowDocuments((v) => !v)}
      />
      <div className="app-body">
        <Chat library={library} />
        {showDocuments && (
          <DocumentsPanel library={library} onClose={() => setShowDocuments(false)} />
        )}
      </div>
    </div>
  );
}

export default App;
