import { FolderOpen } from 'lucide-react';

function Header({ documentsCount, onToggleDocuments }) {
  return (
    <header className="app-header">
      <div>
        <h1>AI Chat Assistant</h1>
        <p>Fai una domanda e verifica la risposta sui tuoi documenti.</p>
      </div>
      <button className="header-btn" onClick={onToggleDocuments}>
        <FolderOpen size={18} />
        Documenti
        <span className="badge">{documentsCount}</span>
      </button>
    </header>
  );
}

export default Header;
