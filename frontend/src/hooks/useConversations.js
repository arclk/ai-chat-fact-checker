import { useCallback, useEffect, useState } from 'react';
import { listConversations } from '../services/api';

function readActiveId(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

// Elenco conversazioni + conversazione attiva (null = nuova chat non ancora salvata).
// La conversazione attiva è ricordata separatamente per ogni utente.
export function useConversations(userId) {
  const ACTIVE_KEY = `active_conversation_id:${userId}`;
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveIdState] = useState(() => readActiveId(ACTIVE_KEY));
  const [loading, setLoading] = useState(true);

  const setActiveId = useCallback((id) => {
    setActiveIdState(id);
    try {
      if (id) localStorage.setItem(ACTIVE_KEY, id);
      else localStorage.removeItem(ACTIVE_KEY);
    } catch {
      // storage non disponibile: la selezione vale solo per questa visita
    }
  }, [ACTIVE_KEY]);

  const refresh = useCallback(async () => {
    try {
      const list = await listConversations();
      setConversations(list);
      return list;
    } catch (err) {
      console.error('Impossibile caricare le conversazioni', err);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh().then((list) => {
      // la conversazione salvata potrebbe non esistere più
      if (list && activeId && !list.some((c) => c.id === activeId)) {
        setActiveId(null);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refresh]);

  return { conversations, activeId, setActiveId, loading, refresh };
}
