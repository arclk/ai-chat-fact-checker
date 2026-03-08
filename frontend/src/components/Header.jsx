import { FolderOpen, Menu } from 'lucide-react';

function Header({ documentsCount, onToggleDocuments, onToggleSidebar }) {
  return (
    <header className="app-header">
      <div className="header-title">
        <button className="icon-btn menu-btn" onClick={onToggleSidebar} aria-label="Conversazioni">
          <Menu size={20} />
        </button>
        <div>
          <h1>AI Chat Assistant</h1>
          <p>Fai una domanda e verifica la risposta sui tuoi documenti.</p>
        </div>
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
