import { Loader2 } from 'lucide-react';
import AuthPage from './components/AuthPage';
import Workspace from './components/Workspace';
import { useAuth } from './context/AuthContext';
import './App.css';

function App() {
  const { user, checking } = useAuth();

  if (checking) {
    return (
      <div className="splash">
        <Loader2 size={28} className="spin" />
      </div>
    );
  }

  // key: cambiando utente lo stato dell'area di lavoro riparte da zero
  return user ? <Workspace key={user.id} /> : <AuthPage />;
}

export default App;
