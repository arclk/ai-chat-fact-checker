import { useCallback, useEffect, useState } from 'react';
import { listDocuments, uploadDocuments, deleteDocument } from '../services/api';

// Stato della libreria documenti condiviso tra pannello e chat
export function useDocuments() {
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    try {
      setDocuments(await listDocuments());
      setError(null);
    } catch (err) {
      setError(err.message || 'Impossibile caricare i documenti');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Mentre Claude scrive l'indice di qualche documento, aggiorna lo stato ogni pochi secondi
  const preparing = documents.some((doc) => doc.index_status === 'pending');
  useEffect(() => {
    if (!preparing) return undefined;
    const timer = setInterval(refresh, 5000);
    return () => clearInterval(timer);
  }, [preparing, refresh]);

  const upload = useCallback(async (files) => {
    setUploading(true);
    setError(null);
    try {
      const created = await uploadDocuments(files);
      setDocuments((prev) => [...created, ...prev]);
      return created;
    } catch (err) {
      setError(err.message || 'Caricamento non riuscito');
      return [];
    } finally {
      setUploading(false);
    }
  }, []);

  const remove = useCallback(async (documentId) => {
    try {
      await deleteDocument(documentId);
      setDocuments((prev) => prev.filter((doc) => doc.id !== documentId));
    } catch (err) {
      setError(err.message || 'Eliminazione non riuscita');
    }
  }, []);

  return { documents, loading, uploading, error, upload, remove, refresh };
}
